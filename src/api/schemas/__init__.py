"""Schemas Pydantic para la API de moderación."""

from src.api.schemas.common import ErrorResponse, HealthResponse
from src.api.schemas.ean import (
    EANValidationRequest,
    EANValidationResponse,
    EANBatchRequest,
    EANBatchResponse,
)
from src.api.schemas.product import (
    ProductMatchRequest,
    ProductMatchResponse,
    ProductMatchBatchRequest,
    ProductMatchBatchResponse,
    MatchedProduct,
)

__all__ = [
    "ErrorResponse",
    "HealthResponse",
    "EANValidationRequest",
    "EANValidationResponse",
    "EANBatchRequest",
    "EANBatchResponse",
    "ProductMatchRequest",
    "ProductMatchResponse",
    "ProductMatchBatchRequest",
    "ProductMatchBatchResponse",
    "MatchedProduct",
]
