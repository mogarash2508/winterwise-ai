"""Read-only DynamoDB repository layer for AnalyzeActivity."""

from repositories.dynamodb_repository import DynamoDBRepository, RepositoryError

__all__ = [
    "DynamoDBRepository",
    "RepositoryError",
]
