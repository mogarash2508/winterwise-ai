"""Read-only DynamoDB repository for AnalyzeActivity.

Retrieves the latest raw item for a supported groundId from WinterWiseData
using Query(ScanIndexForward=False, Limit=1). Performs no normalization and
never executes write or scan operations.

AWS SDK imports (boto3/botocore) are deferred until runtime so unit tests can
inject fake table objects and run completely offline without AWS dependencies.
"""

from __future__ import annotations

from collections.abc import Callable
import copy
from typing import Any

import config


class RepositoryError(Exception):
    """Raised when a DynamoDB read operation fails due to a service or client error.

    Distinguishable from a missing record (which returns ``None``). The public
    message intentionally avoids leaking ARNs, account IDs, credentials, or raw
    AWS error payloads.
    """

    def __init__(
        self,
        message: str = "Failed to retrieve data from the data store.",
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code


def _default_key_condition(ground_id: str) -> Any:
    """Build a boto3 KeyConditionExpression lazily for the partition key."""
    from boto3.dynamodb.conditions import Key

    return Key(config.DYNAMODB_PARTITION_KEY).eq(ground_id)


def _extract_safe_error_code(exc: Exception) -> str | None:
    """Extract a non-sensitive AWS error code if present on a ClientError."""
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        error_info = response.get("Error")
        if isinstance(error_info, dict):
            code = error_info.get("Code")
            if isinstance(code, str) and code:
                return code
    return type(exc).__name__


class DynamoDBRepository:
    """Read-only repository encapsulating WinterWiseData DynamoDB queries."""

    def __init__(
        self,
        table: Any,
        supported_ground_ids: frozenset[str] = config.SUPPORTED_GROUND_IDS,
        key_condition_builder: Callable[[str], Any] | None = None,
    ) -> None:
        """Initialize the repository with an injected DynamoDB Table resource."""
        if table is None:
            raise ValueError("A DynamoDB table object must be provided.")
        self._table = table
        self._supported_ground_ids = supported_ground_ids
        self._key_condition_builder = key_condition_builder or _default_key_condition

    @classmethod
    def from_env(
        cls,
        table_name: str | None = None,
        region_name: str | None = None,
    ) -> DynamoDBRepository:
        """Construct a repository backed by a real boto3 DynamoDB table resource."""
        import boto3

        resolved_table = table_name or config.DYNAMODB_TABLE_NAME
        resolved_region = region_name or config.AWS_REGION
        dynamodb = boto3.resource("dynamodb", region_name=resolved_region)
        table = dynamodb.Table(resolved_table)
        return cls(table=table)

    def _validate_ground_id(self, ground_id: Any) -> str:
        """Ensure ground_id is a supported string before querying DynamoDB."""
        if not isinstance(ground_id, str):
            raise ValueError("groundId must be a string.")
        normalized = ground_id.strip()
        if not normalized:
            raise ValueError("groundId must be a non-empty string.")
        if normalized not in self._supported_ground_ids:
            raise ValueError(f"Unsupported groundId: {normalized}")
        return normalized

    def get_latest_by_ground_id(self, ground_id: str) -> dict[str, Any] | None:
        """Query the most recently ingested item for the given groundId.

        Uses ``Query`` on the primary partition key (``groundId``) sorted
        descending by the ``timestamp`` sort key (``fetchedAt``), with
        ``Limit=1``. Does not filter out ``GROUND_STALE`` and does not
        normalize the returned item.

        Returns:
            A deep copy of the raw DynamoDB item dict, or ``None`` if no
            record exists for ``ground_id``.

        Raises:
            ValueError: If ``ground_id`` is missing, invalid, or unsupported.
            RepositoryError: If DynamoDB fails or returns an invalid response.
        """
        validated_ground_id = self._validate_ground_id(ground_id)
        key_condition = self._key_condition_builder(validated_ground_id)

        try:
            response = self._table.query(
                KeyConditionExpression=key_condition,
                ScanIndexForward=False,
                Limit=1,
            )
        except Exception as exc:
            error_code = _extract_safe_error_code(exc)
            raise RepositoryError(
                message="Failed to retrieve environmental data from DynamoDB.",
                error_code=error_code,
            ) from exc

        if not isinstance(response, dict):
            raise RepositoryError(
                message="Received an invalid response from DynamoDB.",
                error_code="InvalidResponse",
            )

        items = response.get("Items", [])
        if not isinstance(items, list):
            raise RepositoryError(
                message="Received an invalid Items payload from DynamoDB.",
                error_code="InvalidItems",
            )

        if not items:
            return None

        latest = items[0]
        if not isinstance(latest, dict):
            raise RepositoryError(
                message="Received an invalid item structure from DynamoDB.",
                error_code="InvalidItem",
            )

        return copy.deepcopy(latest)
