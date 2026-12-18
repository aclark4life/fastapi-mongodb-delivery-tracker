from datetime import datetime

from models import delivery_message


def make_document(**overrides):
    document = {
        "delivery_id": "D1",
        "gift": "A gift",
        "advent_day": 1,
        "place": "Soho",
        "depot": "King's Cross",
        "origin": {"type": "Point", "coordinates": [-0.1257, 51.5340]},
        "location": {"type": "Point", "coordinates": [-0.13, 51.52]},
        "destination": {"type": "Point", "coordinates": [-0.1364, 51.5136]},
        "distance_left": 100,
        "distance_total": 1000,
        "status": "out_for_delivery",
        "updated_at": datetime(2026, 12, 18, 12, 0, 0),
    }
    document.update(overrides)
    return document


def test_naive_datetime_is_marked_utc():
    message = delivery_message(make_document())

    assert message["updated_at"] == "2026-12-18T12:00:00+00:00"


def test_missing_updated_at_becomes_none():
    message = delivery_message(make_document(updated_at=None))

    assert message["updated_at"] is None


def test_copies_the_delivery_fields():
    message = delivery_message(make_document())

    assert message["delivery_id"] == "D1"
    assert message["distance_left"] == 100
    assert message["status"] == "out_for_delivery"
    assert message["location"] == {"type": "Point", "coordinates": [-0.13, 51.52]}
