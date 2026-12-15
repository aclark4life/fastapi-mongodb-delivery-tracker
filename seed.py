"""Seed advent gift deliveries from a London depot, and optionally simulate them.

Usage:
    python seed.py              # insert/refresh sample deliveries (all trucks at the depot)
    python seed.py --reset      # clear deliveries first, then seed
    python seed.py --simulate   # also drive each truck to its customer via the running API
    python seed.py --loop       # simulate again and again (restarts after every run)
"""
import argparse
import asyncio
import json
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

from pymongo import AsyncMongoClient

from config import settings
from database import DELIVERIES, create_indexes, distance_to_destination

# Every truck leaves this depot (longitude, latitude)
DEPOT_NAME = "King's Cross depot"
DEPOT = (-0.1240, 51.5309)

# (advent_day, gift, customer's neighbourhood, longitude, latitude)
GIFTS = [
    (24, "British tea set", "Hampstead", -0.1780, 51.5560),
    (24, "Scones", "Notting Hill", -0.2050, 51.5094),
    (24, "Mince pies", "Battersea", -0.1480, 51.4750),
    (24, "Christmas pudding", "Brixton", -0.1145, 51.4613),
    (25, "Sunday roast", "Greenwich", -0.0098, 51.4826),
    (25, "Candy canes", "Canary Wharf", -0.0235, 51.5054),
    (25, "Christmas crackers", "Shoreditch", -0.0780, 51.5246),
]

STEP = 0.001  # degrees per tick (~100 m); closer than this and the truck has arrived
TICK_SECONDS = 1
DEPART_EVERY = 6  # ticks between trucks leaving the depot
LOOP_PAUSE = 8  # seconds to wait before a --loop run starts again


def point(lon, lat):
    return {"type": "Point", "coordinates": [lon, lat]}


def sample_deliveries():
    """Each gift starts in a truck at the depot and goes to a customer in London."""
    for i, (advent_day, gift, place, lon, lat) in enumerate(GIFTS, start=1):
        yield {
            "delivery_id": f"london-{i}",
            "advent_day": advent_day,
            "gift": gift,
            "place": place,
            "depot": DEPOT_NAME,
            "origin": point(*DEPOT),
            "location": point(*DEPOT),  # where the truck is now
            "destination": point(lon, lat),
        }


async def reset(database):
    """Delete all deliveries (the collection and its indexes are kept)."""
    result = await database[DELIVERIES].delete_many({})

    # Drop the collections from the earlier vehicles + orders design, if present
    for legacy in ("locations", "orders"):
        await database.drop_collection(legacy)

    print(f"Cleared {result.deleted_count} deliveries (and legacy vehicle/order collections)")


async def seed(database):
    await create_indexes(database)  # creates the 2dsphere + unique indexes
    print("MongoDB connected successfully")

    now = datetime.now(UTC)
    count = 0
    deliveries = database[DELIVERIES]
    for delivery in sample_deliveries():
        await deliveries.update_one(
            {"delivery_id": delivery["delivery_id"]},
            {"$set": {**delivery, "status": "out_for_delivery", "updated_at": now}},
            upsert=True,
        )

        # MongoDB measures the trip: depot to customer, using $geoNear
        trip = await distance_to_destination(
            deliveries, delivery["delivery_id"], delivery["origin"]
        )
        await deliveries.update_one(
            {"delivery_id": delivery["delivery_id"]},
            {"$set": {"distance_total": trip, "distance_left": trip}},
        )
        count += 1

    print(f"Seeded {count} deliveries at the {DEPOT_NAME}")


async def prepare_database(reset_first):
    """Connect to MongoDB, optionally clear the deliveries, then seed them."""
    client = AsyncMongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=5000)
    try:
        database = client.get_database(settings.MONGODB_DATABASE)
        if reset_first:
            await reset(database)
        await seed(database)
    finally:
        await client.close()


def post(url, body=None):
    request = urllib.request.Request(
        url,
        data=json.dumps(body or {}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(request, timeout=5).close()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False  # not found, or already delivered (e.g. by another simulator)
        raise
    return True


def simulate(api):
    """Trucks leave the depot one by one and drive to their customer, then the gift is delivered."""
    trucks = {
        d["delivery_id"]: (d["location"]["coordinates"][:], d["destination"]["coordinates"])
        for d in sample_deliveries()
    }
    delivered = set()
    print("Simulating deliveries, Ctrl+C to stop")
    tick = 0

    while len(delivered) < len(trucks):
        for index, (delivery_id, (pos, (dest_lon, dest_lat))) in enumerate(trucks.items()):
            if delivery_id in delivered or tick < index * DEPART_EVERY:
                continue  # already delivered, or still waiting at the depot

            dx, dy = dest_lon - pos[0], dest_lat - pos[1]
            distance = (dx * dx + dy * dy) ** 0.5
            arrived = distance <= STEP

            if arrived:
                pos[0], pos[1] = dest_lon, dest_lat
            else:
                pos[0] += dx / distance * STEP
                pos[1] += dy / distance * STEP

            if not post(f"{api}/deliveries/{delivery_id}/location", {
                "longitude": pos[0],
                "latitude": pos[1],
            }):
                print(f"{delivery_id} is already delivered, skipping it")
                delivered.add(delivery_id)
                continue

            if arrived:
                post(f"{api}/deliveries/{delivery_id}/deliver")
                delivered.add(delivery_id)

        tick += 1
        time.sleep(TICK_SECONDS)

    print("All gifts delivered")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true",
                        help="delete all deliveries before seeding")
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--loop", action="store_true",
                        help="simulate again and again (implies --simulate)")
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    asyncio.run(prepare_database(args.reset))

    try:
        if args.simulate or args.loop:
            simulate(api=args.api)

        while args.loop:
            time.sleep(LOOP_PAUSE)
            asyncio.run(prepare_database(False))  # puts every truck back at the depot
            simulate(api=args.api)
    except KeyboardInterrupt:
        print("\nStopped")
