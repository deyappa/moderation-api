"""Router para health checks."""

from datetime import datetime

from fastapi import APIRouter, Depends

from src.api import __version__
from src.api.dependencies import get_settings
from src.api.schemas.common import HealthResponse
from src.config.settings import Settings

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    summary="Health Check",
    description="Verifica el estado del servicio y sus dependencias.",
)
async def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """
    Endpoint de health check.

    Retorna:
    - Estado general del servicio
    - Versión de la API
    - Estado de servicios dependientes (DynamoDB, S3)
    """
    services = {}

    # Verificar DynamoDB (básico, sin query real para no afectar performance)
    try:
        if settings.dynamodb_bills_table:
            services["dynamodb"] = "configured"
        else:
            services["dynamodb"] = "not_configured"
    except Exception:
        services["dynamodb"] = "error"

    # Verificar S3
    try:
        if settings.s3_assets_bucket:
            services["s3"] = "configured"
        else:
            services["s3"] = "not_configured"
    except Exception:
        services["s3"] = "error"

    return HealthResponse(
        status="healthy",
        version=__version__,
        environment=settings.environment,
        timestamp=datetime.utcnow(),
        services=services,
    )


@router.get(
    "/ready",
    response_model=HealthResponse,
    summary="Readiness Check",
    description="Verifica si el servicio está listo para recibir tráfico.",
)
async def readiness_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """
    Endpoint de readiness para Kubernetes/ECS.

    Similar a health pero puede incluir verificaciones adicionales
    como conexión a base de datos.
    """
    return await health_check(settings)
