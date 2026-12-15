# One document per gift delivery: the truck's location + the destination
DELIVERIES = "deliveries"


async def create_indexes(database):
    """Create the indexes the app relies on (safe to run repeatedly)."""
    deliveries = database[DELIVERIES]

    # Geospatial indexes: `location` powers $near and the map-area stream,
    # `destination` lets $geoNear measure how far a truck still has to go
    await deliveries.create_index([
        ("location", "2dsphere")
    ])
    await deliveries.create_index([
        ("destination", "2dsphere")
    ])

    # Ensure one document per delivery
    await deliveries.create_index(
        "delivery_id",
        unique=True
    )


async def distance_to_destination(deliveries, delivery_id, point):
    """Metres from `point` to a delivery's destination, measured by MongoDB ($geoNear)."""
    cursor = await deliveries.aggregate([{
        "$geoNear": {
            "near": point,
            "key": "destination",
            "distanceField": "metres",
            "spherical": True,
            "query": {"delivery_id": delivery_id}
        }
    }])
    results = await cursor.to_list(1)

    return results[0]["metres"] if results else None
