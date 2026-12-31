"""Shared validation for the provider client and durable address registry."""

from decimal import Decimal, InvalidOperation
import re


MAX_ID = 2**63 - 1
MAX_IDS = 50  # TeslaMate's maximum localization batch.


class AdapterError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def coordinate(value, limit):
    """Canonical decimal text without float conversion or Decimal rounding."""
    if not isinstance(value, str) or len(value) > 2050 or not re.fullmatch(
        r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,4})?", value
    ):
        raise AdapterError(400, "Invalid coordinates")
    try:
        number = Decimal(value)
        if not number.is_finite() or number.copy_abs() > limit or abs(number.as_tuple().exponent) > 1024 or len(number.as_tuple().digits) > 1024:
            raise InvalidOperation
    except InvalidOperation:
        raise AdapterError(400, "Invalid coordinates") from None
    if not number:
        return "0"
    value = format(number, "f")
    return value.rstrip("0").rstrip(".") if "." in value else value


def request_address(value, allow_positive=False):
    if not isinstance(value, dict) or set(value) - {"osm_id", "osm_type", "lat", "lon", "context"}:
        raise AdapterError(400, "Invalid address")
    identity, kind = value.get("osm_id"), value.get("osm_type")
    if type(identity) is not int or not 0 < abs(identity) <= MAX_ID or kind not in ("node", "way", "relation"):
        raise AdapterError(400, "Invalid identity")
    if identity > 0:
        if not allow_positive:
            raise AdapterError(422, "Unsupported identity")
        # Historical positive identities cannot be treated as trusted OSM sources.
        return None
    if kind != "node":
        raise AdapterError(422, "Unsupported identity")
    if set(value) != {"osm_id", "osm_type", "lat", "lon", "context"}:
        raise AdapterError(400, "Missing address context")
    lat, lon = coordinate(value["lat"], 90), coordinate(value["lon"], 180)
    if lat != value["lat"] or lon != value["lon"]:
        raise AdapterError(400, "Coordinates must be canonical")
    context = value["context"]
    if (not isinstance(context, dict) or set(context) - {"source_osm_type", "source_osm_id", "outside_mainland"}
            or type(context.get("outside_mainland")) is not bool):
        raise AdapterError(400, "Invalid address context")
    source_type, source_id = context.get("source_osm_type"), context.get("source_osm_id")
    if "source_osm_type" in context or "source_osm_id" in context:
        if (source_type not in ("node", "way", "relation") or type(source_id) is not int
                or not 0 < source_id <= MAX_ID):
            raise AdapterError(400, "Invalid source identity")
    return {"osm_id": identity, "osm_type": "node", "lat": lat, "lon": lon, "context": dict(context)}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise AdapterError(400, "Duplicate JSON field")
        result[key] = value
    return result
