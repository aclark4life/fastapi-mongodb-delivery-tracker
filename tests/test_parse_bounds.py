import pytest

from main import parse_bounds


def test_valid_bounds():
    assert parse_bounds({"bounds": [-0.2, 51.4, 0.0, 51.6]}) == (-0.2, 51.4, 0.0, 51.6)


@pytest.mark.parametrize("message", [
    {},                                        # missing bounds
    {"bounds": "not a list"},                  # wrong type
    {"bounds": [-0.2, 51.4]},                  # too few values
    {"bounds": [-0.2, 51.4, 0.0, "north"]},    # non-numeric value
])
def test_malformed_message_returns_none(message):
    assert parse_bounds(message) is None


@pytest.mark.parametrize("bounds", [
    [-0.1, 51.4, -0.2, 51.6],   # west >= east
    [-0.2, 51.6, 0.0, 51.4],   # south >= north
    [-0.2, 51.4, 180.5, 51.6],  # east > 180
    [-180.5, 51.4, 0.0, 51.6],  # west < -180
    [-0.2, -90.5, 0.0, 51.6],   # south < -90
    [-0.2, 51.4, 0.0, 90.5],    # north > 90
])
def test_out_of_range_bounds_return_none(bounds):
    assert parse_bounds({"bounds": bounds}) is None
