"""Non-destructive in-memory stale simulation helper (Module 2.9).

Shifts ONLY the effective air-quality valid timestamp backwards in memory when
``simulateStale=True``. Weather measurements, weather timestamps, ``fetchedAt``,
``analyzedAt``, and the original ``NormalizedReading`` remain unchanged, and
DynamoDB is never written to.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any

import config
from normalizers.reading_normalizer import NormalizedReading


@dataclass(frozen=True)
class SimulationMetadata:
    """Explicit response metadata describing whether stale simulation ran."""

    simulate_stale: bool
    simulated_age_offset_minutes: int | None
    aged_domains: tuple[str, ...]
    note: str | None

    def to_dict(self) -> dict[str, Any]:
        """Return API-contract-aligned dictionary representation."""
        return {
            "simulateStale": self.simulate_stale,
            "simulatedAgeOffsetMinutes": self.simulated_age_offset_minutes,
            "agedDomains": list(self.aged_domains),
            "note": self.note,
        }


def _parse_iso_utc(raw_ts: str | None) -> datetime | None:
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        return None
    candidate = raw_ts.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if dt.tzinfo is None or dt.utcoffset() is None:
        return None
    return dt.astimezone(timezone.utc)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def apply_stale_simulation(
    reading: NormalizedReading,
    *,
    simulate_stale: bool,
    offset_minutes: int = config.SIMULATE_STALE_OFFSET_MINUTES,
) -> tuple[NormalizedReading, SimulationMetadata]:
    """Return an effective reading copy and explicit simulation metadata.

    Never mutates ``reading``. When ``simulate_stale`` is ``True``, only
    ``air_quality.provenance.valid_time`` is shifted backward by
    ``offset_minutes`` if a valid timestamp exists. Missing or invalid
    timestamps are never fabricated.
    """
    config.validate_simulation_config(offset_minutes=offset_minutes)

    if not simulate_stale:
        return reading, SimulationMetadata(
            simulate_stale=False,
            simulated_age_offset_minutes=None,
            aged_domains=(),
            note=None,
        )

    original_aq_valid = reading.air_quality.provenance.valid_time
    parsed_dt = _parse_iso_utc(original_aq_valid)

    if parsed_dt is None:
        return reading, SimulationMetadata(
            simulate_stale=True,
            simulated_age_offset_minutes=offset_minutes,
            aged_domains=(),
            note=(
                "Stale simulation requested, but air-quality validTime was missing "
                "or invalid; no timestamp was fabricated."
            ),
        )

    effective_dt = parsed_dt - timedelta(minutes=offset_minutes)
    effective_aq_valid = _format_utc(effective_dt)

    effective_provenance = replace(
        reading.air_quality.provenance,
        valid_time=effective_aq_valid,
    )
    effective_aq = replace(
        reading.air_quality,
        provenance=effective_provenance,
    )
    effective_reading = replace(
        reading,
        air_quality=effective_aq,
    )

    return effective_reading, SimulationMetadata(
        simulate_stale=True,
        simulated_age_offset_minutes=offset_minutes,
        aged_domains=config.SIMULATE_STALE_AGED_DOMAINS,
        note=(
            f"Simulated staleness applied in memory only (-{offset_minutes} min to "
            "effective air-quality validTime). Original timestamps and DynamoDB were not modified."
        ),
    )
