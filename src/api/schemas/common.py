"""Schemas comunes para la API."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Schema estándar para respuestas de error."""

    error: str = Field(..., description="Código de error")
    message: str = Field(..., description="Mensaje descriptivo del error")
    details: Optional[dict[str, Any]] = Field(
        default=None, description="Detalles adicionales del error"
    )
    timestamp: datetime = Field(
        default_factory=datetime.utcnow, description="Timestamp del error"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "error": "VALIDATION_ERROR",
                "message": "El campo 'ean' es requerido",
                "details": {"field": "ean", "reason": "missing"},
                "timestamp": "2026-01-30T12:00:00Z",
            }
        }
    }


class HealthResponse(BaseModel):
    """Schema para respuesta de health check."""

    status: str = Field(..., description="Estado del servicio")
    version: str = Field(..., description="Versión de la API")
    environment: str = Field(..., description="Ambiente de ejecución")
    timestamp: datetime = Field(
        default_factory=datetime.utcnow, description="Timestamp del check"
    )
    services: dict[str, str] = Field(
        default_factory=dict, description="Estado de servicios dependientes"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "status": "healthy",
                "version": "1.0.0",
                "environment": "production",
                "timestamp": "2026-01-30T12:00:00Z",
                "services": {
                    "dynamodb": "connected",
                    "s3": "connected",
                },
            }
        }
    }
