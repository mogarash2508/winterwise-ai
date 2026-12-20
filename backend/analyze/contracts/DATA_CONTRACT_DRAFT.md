# Data Contract — Actual DynamoDB Schema & Normalized Input for `AnalyzeActivity`

> **Status:** Updated to match actual `backend/ingest/lambda_function.py` (audited read-only).
> **Owner of DynamoDB Schema & Write Path:** Mohanraja S. (`backend/ingest/lambda_function.py`)
> **Consumer (Read-Only):** Karthikeyan S. (`backend/analyze/` — `AnalyzeActivity` Lambda)

> **Important:** This document clearly separates **actual DynamoDB fields** written by `IngestWinterData` from **proposed normalized internal Python fields** consumed by `AnalyzeActivity`. Table DDL / CloudFormation is not stored in this repository, so confirm deployed key schema and IAM policies directly in AWS.

---

## 1. Confirmed Table & Retrieval Configuration

| Property | Value | Source / Verification Status |
| --- | --- | --- |
| AWS Region | `ap-south-1` | Confirmed in `backend/ingest/lambda_function.py` |
| Table Name | `WinterWiseData` | Confirmed in `backend/ingest/lambda_function.py` |
| Partition Key (PK) | `groundId` (`String`) | Inferred from item writes (confirm DDL in AWS) |
| Sort Key (SK) | `timestamp` (`String`, ISO-8601 UTC ending in `Z`, equals `fetchedAt`) | Inferred from item writes (confirm DDL in AWS) |
| Latest Record Retrieval | `Query` on `groundId`, `ScanIndexForward=False`, `Limit=1` | Returns most recently **ingested** item |
| Write Pattern | Single combined weather + air-quality item per `groundId` per run (`put_item`) | Confirmed in `backend/ingest/lambda_function.py` |
| TTL / GSI | None written in code / none referenced | **TBD** (check AWS console if configured) |
| Intended IAM Role | `WinterWiseAnalyzeLambdaRole` | **Not verified** by repository inspection |
| Intended IAM Policy | Read-only `dynamodb:Query` restricted to `WinterWiseData` table ARN (`dynamodb:GetItem` only if actually needed); no write permissions | Intended least-privilege design |

---

## 2. Supported Ground Identifiers

Hardcoded in `backend/ingest/lambda_function.py`:

| `groundId` | `groundName` | Coordinates | Status |
| --- | --- | --- | --- |
| `GROUND_EAST` | East Hostel Ground | `9.8821, 78.0815` | Live (Open-Meteo gridded model) |
| `GROUND_WEST` | West Sports Complex | `9.8950, 78.0650` | Live (Open-Meteo gridded model) |
| `GROUND_CITY` | City Public Ground | `9.9252, 78.1198` | Live (Open-Meteo gridded model) |
| `GROUND_STALE` | Simulated Stale Ground | `9.9400, 78.1400` | **Testing / demo record only** (written when `seed_stale=true`) |

> **Lookup rule:** DynamoDB cannot directly query a location name or arbitrary coordinates using the `groundId` partition key. `AnalyzeActivity` must use an **explicit mapping** from user input to a supported `groundId`.

---

## 3. Actual DynamoDB Attributes → Normalized Python Mapping

| Actual DynamoDB Field | DynamoDB Type | Actual Unit / Semantics | Proposed Normalized Python Path | Transformation / Rule |
| --- | --- | --- | --- | --- |
| `groundId` | `S` | Ground identifier | `location.ground_id` | Preserve; set `location.is_simulated_ground = (groundId == "GROUND_STALE")` |
| `groundName` | `S` | Display name | `location.ground_name` | Preserve |
| `latitude` | `N` (`Decimal`) | Decimal degrees | `location.latitude` | `Decimal` → `float \| None` |
| `longitude` | `N` (`Decimal`) | Decimal degrees | `location.longitude` | `Decimal` → `float \| None` |
| `timestamp` | `S` | ISO-8601 UTC (`== fetchedAt`) | `raw_metadata.dynamodb_sort_key_timestamp` | Sort key only — **not** source valid time |
| `dataSourceType` | `S` | `"gridded-model"` (shared) | `weather.provenance.data_source_type` & `air_quality.provenance.data_source_type` | Map `"gridded-model"` → `"model_based"`; keep objects **separate** |
| `fetchedAt` | `S` | ISO-8601 UTC ingestion time | `weather.provenance.fetched_at` & `air_quality.provenance.fetched_at` | Retrieval time only — **not** source valid time |
| `weatherValidTime` | `S` | ISO-8601 UTC (Open-Meteo `current.time`) | `weather.provenance.valid_time` | Use independently for weather age |
| `airQualityValidTime` | `S` | ISO-8601 UTC (Open-Meteo AQ `current.time`) | `air_quality.provenance.valid_time` | Use independently for air-quality age |
| `sourceTimestamp` | `S` | `min(weatherValidTime, airQualityValidTime)` | `raw_metadata.source_timestamp_min` | **NOT `sourceUpdatedAt`** |
| *(not provided)* | — | Provider update timestamp unavailable | `weather.provenance.source_updated_at`, `air_quality.provenance.source_updated_at` | Always `None` (`TBD` if provider exposes later) |
| `weatherSource` | `S` | `"open-meteo-forecast"` | `weather.provenance.source` | Preserve |
| `airQualitySource` | `S` | `"open-meteo-air-quality"` | `air_quality.provenance.source` | Preserve |
| `distanceKm` | `N` (`Decimal`) | Hardcoded simulated proxy (`0.6`, `1.8`, `3.2`, `6.2`) | `raw_metadata.ingest_distance_km_unverified` | **DO NOT** treat as physical station distance or feed into Confidence Score |
| *(not provided)* | — | No physical station metadata | `air_quality.station.*` | `available: False`, `id: None`, `name: None`, `distance_km: None` |
| `ageMinutes` | `N` (`Decimal`) | Ingest-time snapshot age | *(ignored for scoring)* | **DO NOT TRUST** at query time; recompute from `analyzedAt` |
| `tempC` | `N` (`Decimal`) | °C | `weather.temp_c` | `Decimal` → `float \| None` |
| `humidity` | `N` (`Decimal`) | `%` | `weather.humidity_pct` | `Decimal` → `float \| None` |
| `windSpeedKmh` | `N` (`Decimal`) | `km/h` | `weather.wind_speed_kmh` | `Decimal` → `float \| None` |
| `weatherCode` | `N` (`Decimal`) | WMO numeric weather code | `weather.weather_code` | `Decimal` → `int \| None` |
| `precipitationMm` | `N` (`Decimal`) or `NULL` | `mm` | `weather.precipitation_mm` | `Decimal` → `float \| None` (handle missing/`NULL`) |
| `precipitationIntervalSeconds` *(pending ingest update)* | `N` (`Decimal`) | Positive integral seconds | `weather.precipitation_interval_seconds` | Not yet written by `backend/ingest/lambda_function.py`. Keep `None` when missing/invalid/`<= 0`/non-integral; never assume `900` or `3600`. For `GROUND_STALE`, keep `null` unless actual interval is known. |
| `visibilityM` | `N` (`Decimal`) or `NULL` | **meters (`m`)** | `weather.visibility_km` | Divide by `1000.0`; preserve `None` if `NULL`/missing |
| `pm25` | `N` (`Decimal`) | `µg/m³` | `air_quality.pm25_ug_m3` | `Decimal` → `float \| None` |
| `pm10` | `N` (`Decimal`) | `µg/m³` | `air_quality.pm10_ug_m3` | `Decimal` → `float \| None` |
| `pmUnit` | `S` | `"ug/m3"` | `air_quality.pm_unit` | Preserve |
| `aqi` | `N` (`Decimal`) | US AQI (`us_aqi`) | `air_quality.aqi` | `Decimal` → `float \| int \| None` |
| `aqiScale` | `S` | `"us_aqi"` | `air_quality.aqi_scale` | Set `is_cpcb_national_aqi = False` (never label as CPCB National AQI) |
| `ingestConfidenceScore` | `N` (`Decimal`) | Ingest-time snapshot (0–100) | *(ignored)* | **DO NOT TRUST** — `AnalyzeActivity` computes authoritative score |
| `ingestConfidenceLabel` | `S` | `"HIGH"` / `"MODERATE"` / `"LOW"` | *(ignored)* | **DO NOT TRUST** |

---

## 4. Missing Fields (Not Written by Current Ingestion)

- `weatherSourceUpdatedAt` / `airQualitySourceUpdatedAt`
- Separate `weatherFetchedAt` / `airQualityFetchedAt`
- Separate `weatherDataSourceType` / `airQualityDataSourceType`
- Physical station metadata (`stationId`, `stationName`, `stationLatitude`, `stationLongitude`, `stationDistanceKm`)
- `feelsLike` / `windChill`, textual `weatherCondition` (only numeric WMO `weatherCode`)
- Additional pollutants (`no2`, `so2`, `o3`, `co`)

---

## 5. Normalization & Edge-Case Rules

1. **DynamoDB `Decimal`:** Convert all numeric attributes safely to Python `float`/`int`.
2. **Missing / `NULL` resilience:** Accept omitted keys and explicit DynamoDB `NULL` values on **every** attribute without raising exceptions.
3. **Separate provenance:** Always maintain independent `weather.provenance` and `air_quality.provenance` structures even though DynamoDB stores one shared `dataSourceType`.
4. **No CPCB mislabeling:** `aqi` with `aqiScale: "us_aqi"` must **never** be labeled **CPCB National AQI**.
5. **Simulated ground flag:** `GROUND_STALE` must always be marked `is_simulated_ground: true` and never treated as a real live location.
6. **`simulateStale` isolation:** Never write to or modify DynamoDB.

---

## 6. Remaining Items Requiring Confirmation

1. Confirm deployed `WinterWiseData` key schema (`groundId` PK / `timestamp` SK) and any TTL/GSIs in AWS console.
2. Confirm actual IAM policy attached to `WinterWiseAnalyzeLambdaRole` in AWS console.
3. Confirm EventBridge Scheduler ingestion cadence (**TBD**).
4. Confirm whether `backend/ingest/` plans to add separate provenance/sourceUpdatedAt fields or remove hardcoded `distanceKm` in the future.
