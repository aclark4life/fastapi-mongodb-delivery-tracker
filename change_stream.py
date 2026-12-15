import asyncio
import logging

from fastapi import WebSocket, WebSocketDisconnect
from pymongo.errors import OperationFailure, PyMongoError

from models import delivery_message

logger = logging.getLogger(__name__)

RETRY_DELAY_SECONDS = 5
HISTORY_LOST = 286  # resume token is older than the oplog


async def stream_area(websocket: WebSocket, deliveries, bounds: tuple) -> None:
    """Send one browser every delivery change inside its map area.

    MongoDB does the filtering: the change stream only returns events whose
    truck is inside the map rectangle ($geoWithin).
    """
    west, south, east, north = bounds

    area = {"type": "Polygon", "coordinates": [[
        [west, south], [east, south], [east, north], [west, north], [west, south]
    ]]}

    pipeline = [{"$match": {
        "operationType": {"$in": ["insert", "update", "replace"]},
        "fullDocument.location": {"$geoWithin": {"$geometry": area}},
    }}]

    # Last event we handled, so a retry resumes instead of missing changes
    resume_token = None

    while True:
        try:
            async with await deliveries.watch(
                pipeline,
                full_document="updateLookup",
                resume_after=resume_token,
            ) as stream:
                async for change in stream:
                    resume_token = stream.resume_token

                    await websocket.send_json(
                        delivery_message(change["fullDocument"])
                    )

        except (WebSocketDisconnect, RuntimeError):
            return  # the browser has gone away

        except PyMongoError as error:
            if isinstance(error, OperationFailure) and error.code == HISTORY_LOST:
                resume_token = None  # too old to resume, start fresh

            logger.exception(
                "Change stream failed; retrying in %ss",
                RETRY_DELAY_SECONDS,
            )
            await asyncio.sleep(RETRY_DELAY_SECONDS)
