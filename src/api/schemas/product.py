"""Schemas para matching de productos."""

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class ProductMatchRequest(BaseModel):
    """Request para hacer matching de un producto."""

    product_name: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Nombre del producto a buscar",
    )
    brand: Optional[str] = Field(
        default=None,
        max_length=100,
        description="Marca del producto (opcional, mejora precisión)",
    )
    ean: Optional[str] = Field(
        default=None,
        max_length=20,
        description="Código EAN del producto (opcional, matching exacto si existe)",
    )
    top_k: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Número de resultados a retornar (1-10)",
    )

    @field_validator("product_name", "brand")
    @classmethod
    def strip_and_lower(cls, v: Optional[str]) -> Optional[str]:
        """Normaliza el texto."""
        if v is None:
            return None
        return v.strip()

    model_config = {
        "json_schema_extra": {
            "example": {
                "product_name": "coca cola 2.25l",
                "brand": "coca cola",
                "ean": "7790895008085",
                "top_k": 3,
            }
        }
    }


class MatchedProduct(BaseModel):
    """Producto encontrado en el catálogo."""

    product_id: Optional[str] = Field(default=None, description="ID del producto")
    product_name: str = Field(..., description="Nombre del producto en el catálogo")
    brand: Optional[str] = Field(default=None, description="Marca del producto")
    ean: Optional[str] = Field(default=None, description="EAN del producto")
    confidence: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Confianza del match (0-100)",
    )
    match_type: str = Field(
        ...,
        description="Tipo de match (exact_ean, fuzzy, embedding)",
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "product_id": "abc123",
                "product_name": "Coca Cola Original 2.25L",
                "brand": "Coca Cola",
                "ean": "7790895008085",
                "confidence": 95.5,
                "match_type": "fuzzy",
            }
        }
    }


class ProductMatchResponse(BaseModel):
    """Response de matching de producto."""

    query: str = Field(..., description="Query original")
    matches: list[MatchedProduct] = Field(
        ..., description="Productos encontrados ordenados por confianza"
    )
    best_match: Optional[MatchedProduct] = Field(
        default=None, description="Mejor match (si confidence >= 50)"
    )
    has_match: bool = Field(..., description="Si se encontró un match confiable")

    model_config = {
        "json_schema_extra": {
            "example": {
                "query": "coca cola 2.25l",
                "matches": [
                    {
                        "product_id": "abc123",
                        "product_name": "Coca Cola Original 2.25L",
                        "brand": "Coca Cola",
                        "ean": "7790895008085",
                        "confidence": 95.5,
                        "match_type": "fuzzy",
                    }
                ],
                "best_match": {
                    "product_id": "abc123",
                    "product_name": "Coca Cola Original 2.25L",
                    "brand": "Coca Cola",
                    "ean": "7790895008085",
                    "confidence": 95.5,
                    "match_type": "fuzzy",
                },
                "has_match": True,
            }
        }
    }


class ProductMatchBatchRequest(BaseModel):
    """Request para hacer matching de múltiples productos."""

    products: list[ProductMatchRequest] = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Lista de productos a buscar (máximo 50)",
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "products": [
                    {"product_name": "coca cola 2.25l", "brand": "coca cola"},
                    {"product_name": "pan lactal bimbo"},
                ]
            }
        }
    }


class ProductMatchBatchResponse(BaseModel):
    """Response de matching de múltiples productos."""

    results: list[ProductMatchResponse] = Field(
        ..., description="Resultados de matching"
    )
    total: int = Field(..., description="Total de productos procesados")
    matched_count: int = Field(..., description="Cantidad con match encontrado")
    unmatched_count: int = Field(..., description="Cantidad sin match")

    model_config = {
        "json_schema_extra": {
            "example": {
                "results": [],
                "total": 2,
                "matched_count": 2,
                "unmatched_count": 0,
            }
        }
    }
