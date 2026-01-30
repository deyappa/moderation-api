"""Schemas para validación de EAN."""

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class EANValidationRequest(BaseModel):
    """Request para validar un código EAN."""

    ean: str = Field(
        ...,
        min_length=1,
        max_length=20,
        description="Código EAN a validar (puede incluir caracteres no numéricos)",
    )

    @field_validator("ean")
    @classmethod
    def strip_ean(cls, v: str) -> str:
        """Elimina espacios en blanco."""
        return v.strip()

    model_config = {
        "json_schema_extra": {
            "example": {"ean": "7790895008085"}
        }
    }


class EANValidationResponse(BaseModel):
    """Response de validación de EAN."""

    ean_original: str = Field(..., description="EAN original recibido")
    ean_normalized: Optional[str] = Field(
        default=None, description="EAN normalizado (None si inválido)"
    )
    is_valid: bool = Field(..., description="Si el EAN es válido")
    validation_type: Optional[str] = Field(
        default=None, description="Tipo de EAN detectado (EAN-13, EAN-8, UPC-A, ITF-14)"
    )
    error_message: Optional[str] = Field(
        default=None, description="Mensaje de error si el EAN es inválido"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "ean_original": "7790895008085",
                "ean_normalized": "7790895008085",
                "is_valid": True,
                "validation_type": "EAN-13",
                "error_message": None,
            }
        }
    }


class EANBatchRequest(BaseModel):
    """Request para validar múltiples EANs."""

    eans: list[str] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Lista de EANs a validar (máximo 100)",
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "eans": ["7790895008085", "7791913005604", "invalid123"]
            }
        }
    }


class EANBatchResponse(BaseModel):
    """Response de validación de múltiples EANs."""

    results: list[EANValidationResponse] = Field(
        ..., description="Resultados de validación"
    )
    total: int = Field(..., description="Total de EANs procesados")
    valid_count: int = Field(..., description="Cantidad de EANs válidos")
    invalid_count: int = Field(..., description="Cantidad de EANs inválidos")

    model_config = {
        "json_schema_extra": {
            "example": {
                "results": [
                    {
                        "ean_original": "7790895008085",
                        "ean_normalized": "7790895008085",
                        "is_valid": True,
                        "validation_type": "EAN-13",
                        "error_message": None,
                    }
                ],
                "total": 3,
                "valid_count": 2,
                "invalid_count": 1,
            }
        }
    }
