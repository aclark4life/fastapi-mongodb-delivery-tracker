
import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pymongo import AsyncMongoClient

from change_stream import stream_area
from config import settings
from database import DELIVERIES, create_indexes, distance_to_destination
from models import LocationUpdate, delivery_message

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ARRIVING_METERS = 500  # a truck this close to its customer is "arriving"
MAX_RESULTS = 1000  # cap for the nearby search; use skip/limit to paginate in a real app


# Application lifecycle: the MongoDB client lives on the app, so there are no globals
@asynccontextmanager
async def db_lifespan(app: FastAPI):

    # Startup: connect to MongoDB
    app.state.mongodb_client = AsyncMongoClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=5000
    )
    app.state.database = app.state.mongodb_client.get_database(settings.MONGODB_DATABASE)

    # Validate the settings before any database work; a missing URI fails here,
    # not at import time, so the module stays importable (and testable) without a .env
    settings.validate()

    # ping raises on failure, so reaching the next line means the cluster answered
    await app.state.database.command("ping")
    logger.info("MongoDB connected successfully")

    await create_indexes(app.state.database)

    yield

    # Close MongoDB connection
    await app.state.mongodb_client.close()


app = FastAPI(
    title="Real-Time Location Tracking API",
    description="FastAPI + MongoDB Change Streams + WebSockets",
    version="1.0.0",
    lifespan=db_lifespan
)

# Serve the UI from ./static at /ui
app.mount("/ui", StaticFiles(directory="static", html=True), name="ui")


# Health check
@app.get("/")
async def root():

    return {
        "message": "Location Tracking API is running"
    }


# Move the truck carrying a gift (the change stream pushes this to clients)
@app.post("/deliveries/{delivery_id}/location")
async def update_location(delivery_id: str, data: LocationUpdate):

    deliveries = app.state.database[DELIVERIES]

    location = {
        "type": "Point",
        "coordinates": [
            data.longitude,
            data.latitude
        ]
    }

    # MongoDB measures how far the truck is from its customer ($geoNear).
    # This read and the write below are two operations, so concurrent updates for
    # one truck can interleave. An update pipeline cannot run $geoNear, so the
    # two-step approach is the pragmatic choice here.
    distance_left = await distance_to_destination(deliveries, delivery_id, location)

    if distance_left is None:
        raise HTTPException(
            status_code=404,
            detail="Delivery not found or already delivered"
        )

    result = await deliveries.update_one(
        {"delivery_id": delivery_id, "status": {"$ne": "delivered"}},
        {"$set": {
            "location": location,
            "distance_left": distance_left,
            "status": "arriving" if distance_left <= ARRIVING_METERS else "out_for_delivery",
            "updated_at": datetime.now(UTC)
        }}
    )

    if result.matched_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Delivery not found or already delivered"
        )

    return {
        "message": "Location updated successfully",
        "delivery_id": delivery_id,
        "location": location
    }


def parse_bounds(message) -> tuple | None:
    """Read {"bounds": [west, south, east, north]}; None if it is missing or invalid."""
    try:
        west, south, east, north = (float(b) for b in message["bounds"])
    except (KeyError, TypeError, ValueError):
        return None

    valid = -180 <= west < east <= 180 and -90 <= south < north <= 90

    return (west, south, east, north) if valid else None


async def stop(task):
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


# WebSocket endpoint: each browser gets its own change stream, filtered by MongoDB to its map area
@app.websocket("/ws/locations")
async def location_websocket(websocket: WebSocket):

    await websocket.accept()

    watcher = None

    try:

        while True:
            # Client sends its map bounds ({"bounds": [west, south, east, north]});
            # anything else (e.g. a ping) just keeps the connection alive
            try:
                message = await websocket.receive_json()
            except ValueError:
                continue

            bounds = parse_bounds(message)

            if bounds:
                # The map moved: replace the stream with one for the new area
                await stop(watcher)
                watcher = asyncio.create_task(
                    stream_area(websocket, app.state.database[DELIVERIES], bounds)
                )

    except WebSocketDisconnect:
        pass

    finally:
        await stop(watcher)


# Deliveries whose truck is near a point (native geospatial $near query)
@app.get("/deliveries/nearby")
async def nearby_deliveries(
    longitude: float = Query(ge=-180, le=180),
    latitude: float = Query(ge=-90, le=90),
    radius: int = Query(default=5000, gt=0, le=100000)
):

    deliveries = app.state.database[DELIVERIES]

    try:

        results = await deliveries.find({
            "location": {
                "$near": {
                    "$geometry": {
                        "type": "Point",
                        "coordinates": [
                            longitude,
                            latitude
                        ]
                    },
                    "$maxDistance": radius
                }
            }
        }).to_list(MAX_RESULTS)

        return [delivery_message(delivery) for delivery in results]

    except Exception:
        logger.exception("Nearby delivery search failed")
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve nearby deliveries"
        )


# Mark a gift as delivered (the change stream pushes this to clients)
@app.post("/deliveries/{delivery_id}/deliver")
async def deliver(delivery_id: str):

    deliveries = app.state.database[DELIVERIES]

    result = await deliveries.update_one(
        {"delivery_id": delivery_id, "status": {"$ne": "delivered"}},
        {"$set": {
            "status": "delivered",
            "distance_left": 0,
            "updated_at": datetime.now(UTC)
        }}
    )

    if result.matched_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Delivery not found or already delivered"
        )

    return {"message": "Gift delivered", "delivery_id": delivery_id}
