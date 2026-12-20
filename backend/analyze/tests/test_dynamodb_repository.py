"""Offline unit tests for the read-only DynamoDB repository."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import sys
import unittest
from typing import Any

ANALYZE_DIR = Path(__file__).resolve().parent.parent
if str(ANALYZE_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZE_DIR))

from repositories import DynamoDBRepository, RepositoryError  # noqa: E402


class _FakeKeyExpression:
    """Simple key-condition capture object used instead of boto3 Key."""

    def __init__(self, key_name: str, value: str) -> None:
        self.key_name = key_name
        self.value = value


class _FakeDynamoDBTable:
    """In-memory fake DynamoDB Table that records query calls and forbids writes."""

    def __init__(
        self,
        items_by_ground: dict[str, list[dict[str, Any]]] | None = None,
        error: Exception | None = None,
        raw_response: Any = None,
    ) -> None:
        self.items_by_ground = items_by_ground or {}
        self.error = error
        self.raw_response = raw_response
        self.query_calls: list[dict[str, Any]] = []
        self.forbidden_calls: list[str] = []

    def query(self, **kwargs: Any) -> Any:
        self.query_calls.append(kwargs)
        if self.error is not None:
            raise self.error
        if self.raw_response is not None:
            return self.raw_response

        expr = kwargs["KeyConditionExpression"]
        ground_id = expr.value
        items = list(self.items_by_ground.get(ground_id, []))
        if kwargs.get("ScanIndexForward") is False:
            items.sort(key=lambda item: item.get("timestamp", ""), reverse=True)
        else:
            items.sort(key=lambda item: item.get("timestamp", ""))
        limit = kwargs.get("Limit")
        if isinstance(limit, int):
            items = items[:limit]
        return {"Items": items}

    def scan(self, *args: Any, **kwargs: Any) -> None:
        self.forbidden_calls.append("scan")
        raise AssertionError("scan must never be called")

    def get_item(self, *args: Any, **kwargs: Any) -> None:
        self.forbidden_calls.append("get_item")
        raise AssertionError("get_item must never be called for latest retrieval")

    def put_item(self, *args: Any, **kwargs: Any) -> None:
        self.forbidden_calls.append("put_item")
        raise AssertionError("put_item must never be called")

    def update_item(self, *args: Any, **kwargs: Any) -> None:
        self.forbidden_calls.append("update_item")
        raise AssertionError("update_item must never be called")

    def delete_item(self, *args: Any, **kwargs: Any) -> None:
        self.forbidden_calls.append("delete_item")
        raise AssertionError("delete_item must never be called")


def _sample_item(ground_id: str, timestamp: str, valid_time: str) -> dict[str, Any]:
    """Return a raw DynamoDB-style item mirroring backend/ingest/lambda_function.py."""
    return {
        "groundId": ground_id,
        "timestamp": timestamp,
        "groundName": "East Hostel Ground",
        "latitude": Decimal("9.8821"),
        "longitude": Decimal("78.0815"),
        "dataSourceType": "gridded-model",
        "fetchedAt": timestamp,
        "sourceTimestamp": valid_time,
        "weatherValidTime": valid_time,
        "airQualityValidTime": valid_time,
        "distanceKm": Decimal("0.6"),
        "visibilityM": Decimal("10000"),
        "precipitationMm": Decimal("0.0"),
        "aqi": Decimal("64"),
        "aqiScale": "us_aqi",
        "ingestConfidenceScore": Decimal("92"),
    }


def _make_repo(table: _FakeDynamoDBTable) -> DynamoDBRepository:
    return DynamoDBRepository(
        table=table,
        key_condition_builder=lambda gid: _FakeKeyExpression("groundId", gid),
    )


class TestDynamoDBRepository(unittest.TestCase):
    """Tests covering read-only Query semantics and error isolation."""

    def test_queries_correct_ground_id_descending_limit_one(self) -> None:
        older = _sample_item(
            "GROUND_EAST",
            "2026-12-19T05:00:00Z",
            "2026-12-19T04:45:00Z",
        )
        newer = _sample_item(
            "GROUND_EAST",
            "2026-12-19T06:10:00Z",
            "2026-12-19T06:00:00Z",
        )
        table = _FakeDynamoDBTable({"GROUND_EAST": [older, newer]})
        repo = _make_repo(table)

        result = repo.get_latest_by_ground_id("GROUND_EAST")

        self.assertEqual(len(table.query_calls), 1)
        call = table.query_calls[0]
        expr = call["KeyConditionExpression"]
        self.assertEqual(expr.key_name, "groundId")
        self.assertEqual(expr.value, "GROUND_EAST")
        self.assertIs(call["ScanIndexForward"], False)
        self.assertEqual(call["Limit"], 1)
        self.assertEqual(result, newer)
        self.assertEqual(table.forbidden_calls, [])

    def test_preserves_raw_item_and_does_not_mutate_original(self) -> None:
        original = _sample_item(
            "GROUND_WEST",
            "2026-12-19T06:10:00Z",
            "2026-12-19T05:50:00Z",
        )
        table = _FakeDynamoDBTable({"GROUND_WEST": [original]})
        repo = _make_repo(table)

        result = repo.get_latest_by_ground_id("GROUND_WEST")
        assert result is not None

        # Verify raw types and unnormalized attributes are preserved.
        self.assertIsInstance(result["visibilityM"], Decimal)
        self.assertEqual(result["dataSourceType"], "gridded-model")
        self.assertEqual(result["timestamp"], "2026-12-19T06:10:00Z")
        self.assertEqual(result["weatherValidTime"], "2026-12-19T05:50:00Z")

        # Verify caller mutation does not affect the stored original item.
        result["aqi"] = Decimal("999")
        result["timestamp"] = "MUTATED"
        self.assertEqual(original["aqi"], Decimal("64"))
        self.assertEqual(original["timestamp"], "2026-12-19T06:10:00Z")

    def test_empty_result_returns_none(self) -> None:
        table = _FakeDynamoDBTable({})
        repo = _make_repo(table)

        result = repo.get_latest_by_ground_id("GROUND_CITY")
        self.assertIsNone(result)
        self.assertEqual(table.forbidden_calls, [])

    def test_ground_stale_can_be_queried_without_filtering(self) -> None:
        stale = _sample_item(
            "GROUND_STALE",
            "2026-12-19T06:10:00Z",
            "2026-12-19T03:50:00Z",
        )
        table = _FakeDynamoDBTable({"GROUND_STALE": [stale]})
        repo = _make_repo(table)

        result = repo.get_latest_by_ground_id("GROUND_STALE")
        self.assertEqual(result, stale)
        self.assertEqual(table.query_calls[0]["KeyConditionExpression"].value, "GROUND_STALE")

    def test_service_error_raises_repository_error_with_safe_message(self) -> None:
        class _FakeClientError(Exception):
            def __init__(self) -> None:
                super().__init__(
                    "User arn:aws:iam::123456789012:role/Secret is not authorized"
                )
                self.response = {"Error": {"Code": "AccessDeniedException"}}

        table = _FakeDynamoDBTable(error=_FakeClientError())
        repo = _make_repo(table)

        with self.assertRaises(RepositoryError) as ctx:
            repo.get_latest_by_ground_id("GROUND_EAST")

        self.assertEqual(ctx.exception.error_code, "AccessDeniedException")
        self.assertNotIn("123456789012", ctx.exception.message)
        self.assertNotIn("arn:aws", ctx.exception.message)
        self.assertIsInstance(ctx.exception.__cause__, _FakeClientError)

    def test_invalid_response_structure_raises_repository_error(self) -> None:
        for bad_response in ("not-a-dict", {"Items": "not-a-list"}, {"Items": ["bad-item"]}):
            with self.subTest(bad_response=bad_response):
                table = _FakeDynamoDBTable(raw_response=bad_response)
                repo = _make_repo(table)
                with self.assertRaises(RepositoryError):
                    repo.get_latest_by_ground_id("GROUND_EAST")

    def test_invalid_ground_ids_rejected_before_querying(self) -> None:
        table = _FakeDynamoDBTable({})
        repo = _make_repo(table)

        for bad_id in ("", "   ", "GROUND_UNKNOWN", "ground_east", 123, None):
            with self.subTest(bad_id=bad_id):
                with self.assertRaises(ValueError):
                    repo.get_latest_by_ground_id(bad_id)  # type: ignore[arg-type]

        self.assertEqual(len(table.query_calls), 0)
        self.assertEqual(table.forbidden_calls, [])

    def test_constructor_rejects_none_table(self) -> None:
        with self.assertRaises(ValueError):
            DynamoDBRepository(table=None)


if __name__ == "__main__":
    unittest.main()
