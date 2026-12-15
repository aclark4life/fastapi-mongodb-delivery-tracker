
from datetime import UTC

from pydantic import BaseModel, Field


def delivery_message(document: dict) -> dict:
    """JSON-safe view of a delivery, shared by the REST API and the change stream."""
    updated_at = document.get("updated_at")

    return {
        "delivery_id": document["delivery_id"],
        "gift": document["gift"],
        "advent_day": document["advent_day"],
        "place": document["place"],  # the customer's neighbourhood
        "depot": document["depot"],
        "origin": document["origin"],  # where the truck started
        "location": document["location"],  # where the truck is now
        "destination": document["destination"],
        "distance_left": document["distance_left"],  # metres to go, measured by $geoNear
        "distance_total": document["distance_total"],  # metres from depot to customer
        "status": document["status"],  # out_for_delivery | arriving | delivered
        # MongoDB stores UTC but returns naive datetimes; mark them UTC so browsers read the right time
        "updated_at": updated_at.replace(tzinfo=UTC).isoformat() if updated_at else None,
    }


class LocationUpdate(BaseModel):
    latitude: float = Field(
        ge=-90,
        le=90
    )

    longitude: float = Field(
        ge=-180,
        le=180
    )
