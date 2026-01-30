"""Router para validación de códigos EAN."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.dependencies import get_ean_service
from src.api.schemas.ean import (
    EANBatchRequest,
    EANBatchResponse,
    EANValidationRequest,
    EANValidationResponse,
)
from src.services.ean_normalization import EANNormalizationService

router = APIRouter(prefix="/ean", tags=["EAN Validation"])


def _detect_ean_type(ean: str) -> Optional[str]:
    """Detecta el tipo de EAN basado en su longitud."""
    length = len(ean)
    if length == 13:
        return "EAN-13"
    elif length == 8:
        return "EAN-8"
    elif length == 12:
        return "UPC-A"
    elif length == 14:
        return "ITF-14"
    return None


def _get_error_message(ean_original: str, ean_cleaned: str) -> str:
    """Genera mensaje de error descriptivo."""
    if not ean_cleaned:
        return "EAN vacío o solo contiene caracteres no numéricos"

    length = len(ean_cleaned)
    if length < 8:
        return f"EAN muy corto ({length} dígitos). Mínimo 8 dígitos"
    if length > 14:
        return f"EAN muy largo ({length} dígitos). Máximo 14 dígitos"
    if ean_cleaned.startswith("000000"):
        return "EAN con 6+ ceros iniciales (código interno)"
    if ean_cleaned.lstrip("0").startswith("5"):
        return "EAN tipo PLU interno (comienza con 5)"

    return "Checksum inválido o formato no reconocido"


@router.post(
    "/validate",
    response_model=EANValidationResponse,
    summary="Validar un EAN",
    description="Valida y normaliza un código EAN individual.",
    responses={
        200: {"description": "EAN procesado (puede ser válido o inválido)"},
        422: {"description": "Error de validación en el request"},
    },
)
async def validate_ean(
    request: EANValidationRequest,
    ean_service: EANNormalizationService = Depends(get_ean_service),
) -> EANValidationResponse:
    """
    Valida un código EAN y retorna su forma normalizada.

    El servicio:
    - Limpia caracteres no numéricos
    - Valida checksum GS1
    - Normaliza formatos (14→13, 13→8 cuando aplica)
    - Detecta códigos internos (PLU) y los rechaza

    **Casos de uso:**
    - Validar EAN antes de guardar en base de datos
    - Verificar si un EAN de OCR es correcto
    - Normalizar EANs de diferentes fuentes
    """
    ean_cleaned = ean_service.clean_ean_string(request.ean)
    ean_normalized = ean_service.normalize_ean(request.ean)

    is_valid = ean_normalized is not None
    validation_type = _detect_ean_type(ean_normalized) if ean_normalized else None
    error_message = None if is_valid else _get_error_message(request.ean, ean_cleaned)

    return EANValidationResponse(
        ean_original=request.ean,
        ean_normalized=ean_normalized,
        is_valid=is_valid,
        validation_type=validation_type,
        error_message=error_message,
    )


@router.post(
    "/validate/batch",
    response_model=EANBatchResponse,
    summary="Validar múltiples EANs",
    description="Valida y normaliza hasta 100 códigos EAN en una sola llamada.",
    responses={
        200: {"description": "EANs procesados"},
        422: {"description": "Error de validación en el request"},
    },
)
async def validate_ean_batch(
    request: EANBatchRequest,
    ean_service: EANNormalizationService = Depends(get_ean_service),
) -> EANBatchResponse:
    """
    Valida múltiples códigos EAN en batch.

    Útil para:
    - Validar todos los EANs de un ticket
    - Importación masiva de productos
    - Verificación de catálogos

    **Límite:** Máximo 100 EANs por request.
    """
    results: list[EANValidationResponse] = []

    for ean in request.eans:
        ean_cleaned = ean_service.clean_ean_string(ean)
        ean_normalized = ean_service.normalize_ean(ean)

        is_valid = ean_normalized is not None
        validation_type = _detect_ean_type(ean_normalized) if ean_normalized else None
        error_message = None if is_valid else _get_error_message(ean, ean_cleaned)

        results.append(
            EANValidationResponse(
                ean_original=ean,
                ean_normalized=ean_normalized,
                is_valid=is_valid,
                validation_type=validation_type,
                error_message=error_message,
            )
        )

    valid_count = sum(1 for r in results if r.is_valid)

    return EANBatchResponse(
        results=results,
        total=len(results),
        valid_count=valid_count,
        invalid_count=len(results) - valid_count,
    )
