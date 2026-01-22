"""
Repositorios de acceso a datos
"""
from .dynamodb_repository import DynamoDBRepository
from .moderation_dynamodb_repository import ModerationDynamoDBRepository

__all__ = ["DynamoDBRepository", "ModerationDynamoDBRepository"]
