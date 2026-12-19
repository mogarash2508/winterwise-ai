"""AWS Lambda function for WinterWise AI + Clear Air Window data ingestion.

Fetches live weather and air quality metrics from Open-Meteo for three
grounds in Madurai, Tamil Nadu, computes data freshness and confidence scores,
and persists the records to DynamoDB.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import urllib.error
import urllib.request

import boto3

DYNAMODB_TABLE_NAME = "WinterWiseData"
AWS_REGION = "ap-south-1"
REQUEST_TIMEOUT_SECONDS = 15

WEATHER_SOURCE = "open-meteo-forecast"
AIR_QUALITY_SOURCE = "open-meteo-air-quality"
DATA_SOURCE_TYPE = "gridded-model"
AQI_SCALE = "us_aqi"
PM_UNIT = "ug/m3"

LOCATIONS = [
    {
        "groundId": "GROUND_EAST",
        "groundName": "East Hostel Ground",
        "lat": 9.8821,
        "lon": 78.0815,
        "distanceKm": 0.6,
    },
    {
        "groundId": "GROUND_WEST",
        "groundName": "West Sports Complex",
        "lat": 9.8950,
        "lon": 78.0650,
        "distanceKm": 1.8,
    },
    {
        "groundId": "GROUND_CITY",
        "groundName": "City Public Ground",
        "lat": 9.9252,
        "lon": 78.1198,
        "distanceKm": 3.2,
    },
]

_dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)


def _to_decimal(value):
    """Convert non-null numeric values to Decimal for DynamoDB compatibility."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _json_default(obj):
    """Serialize Decimal objects for JSON responses."""
    if isinstance(obj, Decimal):
        if obj == obj.to_integral_value():
            return int(obj)
        return float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _format_utc(dt):
    """Format a datetime object as an ISO-8601 UTC string ending in Z."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_utc(timestamp_str):
    """Parse an ISO-8601 timestamp string into a timezone-aware UTC datetime."""
    normalized = timestamp_str.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fetch_json(url):
    """Fetch and decode JSON from a URL using urllib.request."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "WinterWiseAI-Ingest/1.0"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        if response.status != 200:
            raise RuntimeError(f"Unexpected HTTP {response.status} from {url}")
        return json.loads(response.read().decode("utf-8"))


def _compute_confidence(age_minutes, distance_km):
    """Compute confidence score (0-100) and label from age and distance."""
    score = max(0, min(100, round(100 - (0.5 * age_minutes) - (5 * distance_km))))
    if score >= 75:
        label = "HIGH"
    elif score >= 40:
        label = "MODERATE"
    else:
        label = "LOW"
    return score, label


def _build_live_item(location, fetched_dt):
    """Fetch Open-Meteo weather and air quality data and build a DynamoDB item."""
    lat = location["lat"]
    lon = location["lon"]

    weather_url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code,precipitation,visibility"
        f"&timezone=UTC"
    )
    air_quality_url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality"
        f"?latitude={lat}&longitude={lon}"
        f"&current=pm2_5,pm10,us_aqi"
        f"&timezone=UTC"
    )

    weather_data = _fetch_json(weather_url)
    air_quality_data = _fetch_json(air_quality_url)

    weather_current = weather_data["current"]
    aq_current = air_quality_data["current"]

    # Use the older of the two source timestamps so age reflects the stalest input.
    weather_dt = _parse_utc(weather_current["time"])
    aq_dt = _parse_utc(aq_current["time"])
    source_dt = min(weather_dt, aq_dt)

    fetched_at = _format_utc(fetched_dt)
    weather_valid_time = _format_utc(weather_dt)
    aq_valid_time = _format_utc(aq_dt)
    source_timestamp = _format_utc(source_dt)
    age_minutes = max(0, round((fetched_dt - source_dt).total_seconds() / 60))

    distance_km = location["distanceKm"]
    ingest_confidence_score, ingest_confidence_label = _compute_confidence(
        age_minutes, distance_km
    )

    return {
        "groundId": location["groundId"],
        "timestamp": fetched_at,
        "groundName": location["groundName"],
        "latitude": _to_decimal(lat),
        "longitude": _to_decimal(lon),
        "dataSourceType": DATA_SOURCE_TYPE,
        "fetchedAt": fetched_at,
        "sourceTimestamp": source_timestamp,
        "weatherValidTime": weather_valid_time,
        "airQualityValidTime": aq_valid_time,
        "weatherSource": WEATHER_SOURCE,
        "airQualitySource": AIR_QUALITY_SOURCE,
        "distanceKm": _to_decimal(distance_km),
        "ageMinutes": _to_decimal(age_minutes),
        "tempC": _to_decimal(weather_current["temperature_2m"]),
        "humidity": _to_decimal(weather_current["relative_humidity_2m"]),
        "windSpeedKmh": _to_decimal(weather_current["wind_speed_10m"]),
        "weatherCode": _to_decimal(weather_current["weather_code"]),
        "precipitationMm": _to_decimal(weather_current.get("precipitation")),
        "precipitationIntervalSeconds": _to_decimal(weather_current.get("interval")),
        "visibilityM": _to_decimal(weather_current.get("visibility")),
        "pm25": _to_decimal(aq_current["pm2_5"]),
        "pm10": _to_decimal(aq_current["pm10"]),
        "aqi": _to_decimal(aq_current["us_aqi"]),
        "aqiScale": AQI_SCALE,
        "pmUnit": PM_UNIT,
        "ingestConfidenceScore": _to_decimal(ingest_confidence_score),
        "ingestConfidenceLabel": ingest_confidence_label,
    }


def _build_stale_item(fetched_dt):
    """Build a simulated stale record for stale-data detection demos."""
    age_minutes = 140
    fetched_at = _format_utc(fetched_dt)
    source_timestamp = _format_utc(fetched_dt - timedelta(minutes=age_minutes))

    return {
        "groundId": "GROUND_STALE",
        "timestamp": fetched_at,
        "groundName": "Simulated Stale Ground",
        "latitude": _to_decimal(9.9400),
        "longitude": _to_decimal(78.1400),
        "dataSourceType": DATA_SOURCE_TYPE,
        "fetchedAt": fetched_at,
        "sourceTimestamp": source_timestamp,
        "weatherValidTime": source_timestamp,
        "airQualityValidTime": source_timestamp,
        "weatherSource": WEATHER_SOURCE,
        "airQualitySource": AIR_QUALITY_SOURCE,
        "distanceKm": _to_decimal(6.2),
        "ageMinutes": _to_decimal(age_minutes),
        "tempC": _to_decimal(18.5),
        "humidity": _to_decimal(62),
        "windSpeedKmh": _to_decimal(9.0),
        "weatherCode": _to_decimal(3),
        "precipitationMm": _to_decimal(0.0),
        "precipitationIntervalSeconds": None,
        "visibilityM": _to_decimal(8000),
        "pm25": _to_decimal(12.4),
        "pm10": _to_decimal(21.0),
        "aqi": _to_decimal(45),
        "aqiScale": AQI_SCALE,
        "pmUnit": PM_UNIT,
        "ingestConfidenceScore": _to_decimal(0),
        "ingestConfidenceLabel": "LOW",
    }


def lambda_handler(event, context):
    """AWS Lambda entrypoint."""
    event = event or {}
    fetched_dt = datetime.now(timezone.utc)
    table = _dynamodb.Table(DYNAMODB_TABLE_NAME)

    ingested_items = []
    errors = []

    for location in LOCATIONS:
        try:
            item = _build_live_item(location, fetched_dt)
            table.put_item(Item=item)
            ingested_items.append(item)
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, RuntimeError) as exc:
            errors.append(
                {
                    "groundId": location["groundId"],
                    "error": str(exc),
                }
            )

    if event.get("seed_stale") is True:
        stale_item = _build_stale_item(fetched_dt)
        table.put_item(Item=stale_item)
        ingested_items.append(stale_item)

    response_payload = {
        "message": f"Successfully ingested {len(ingested_items)} item(s).",
        "count": len(ingested_items),
        "items": ingested_items,
    }
    if errors:
        response_payload["errors"] = errors

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(response_payload, default=_json_default),
    }
