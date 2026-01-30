"""
FastAPI Application para el sistema de moderación de Deyappa.

Este módulo configura la aplicación FastAPI con:
- Routers para cada dominio (EAN, Product, Health)
- Middleware de logging y CORS
- Manejo centralizado de errores
- Documentación OpenAPI
"""

import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api import __version__
from src.api.dependencies import get_settings, get_brands_catalog
from src.api.routers import ean_router, health_router, product_router
from src.api.schemas.common import ErrorResponse

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# =============================================================================
# LIFECYCLE
# =============================================================================


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Maneja el ciclo de vida de la aplicación.

    Startup:
    - Pre-carga el catálogo de productos en memoria
    - Verifica conexiones a servicios externos

    Shutdown:
    - Limpia recursos si es necesario
    """
    # Startup
    logger.info("=" * 60)
    logger.info(f"🚀 Iniciando Moderation API v{__version__}")
    logger.info("=" * 60)

    settings = get_settings()
    logger.info(f"📍 Environment: {settings.environment}")

    # Pre-cargar catálogo de productos
    logger.info("📦 Pre-cargando catálogo de productos...")
    try:
        catalog = get_brands_catalog()
        logger.info(f"✅ Catálogo cargado: {len(catalog)} productos")
    except Exception as e:
        logger.warning(f"⚠️ No se pudo cargar catálogo: {e}")

    logger.info("✅ API lista para recibir requests")
    logger.info("=" * 60)

    yield

    # Shutdown
    logger.info("👋 Cerrando Moderation API...")


# =============================================================================
# APP CONFIGURATION
# =============================================================================


def create_app() -> FastAPI:
    """
    Factory function para crear la aplicación FastAPI.

    Permite crear múltiples instancias para testing.
    """
    settings = get_settings()

    app = FastAPI(
        title="Deyappa Moderation API",
        description="""
## API de Moderación para el Sistema de Cashback de Deyappa

Esta API expone endpoints para:

### 🏷️ Validación de EAN
- Validar y normalizar códigos EAN (EAN-13, EAN-8, UPC-A, ITF-14)
- Detectar códigos internos (PLU)
- Batch processing de hasta 100 EANs

### 🔗 Matching de Productos
- Buscar productos en el catálogo usando fuzzy matching
- Match por EAN exacto cuando disponible
- Batch processing de hasta 50 productos

### 💚 Health Checks
- Estado del servicio
- Readiness para Kubernetes/ECS

---

**Nota:** Esta API usa matching básico (fuzzy) optimizado para baja latencia.
Para matching avanzado con embeddings, usar el pipeline batch via CLI.
        """,
        version=__version__,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # -------------------------------------------------------------------------
    # CORS Middleware
    # -------------------------------------------------------------------------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://localhost:8080",
            "https://*.deyappa.com",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # -------------------------------------------------------------------------
    # Request Logging Middleware
    # -------------------------------------------------------------------------
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        """Log todas las requests con timing."""
        start_time = time.time()

        # Generar request ID
        request_id = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{id(request)}"

        # Log request
        logger.info(
            f"➡️  [{request_id}] {request.method} {request.url.path}"
        )

        # Procesar request
        response = await call_next(request)

        # Calcular duración
        duration_ms = (time.time() - start_time) * 1000

        # Log response
        logger.info(
            f"⬅️  [{request_id}] {response.status_code} ({duration_ms:.1f}ms)"
        )

        # Agregar headers útiles
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-Ms"] = f"{duration_ms:.1f}"

        return response

    # -------------------------------------------------------------------------
    # Exception Handlers
    # -------------------------------------------------------------------------
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        """Maneja excepciones no capturadas."""
        logger.error(f"❌ Unhandled exception: {exc}", exc_info=True)

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                error="INTERNAL_ERROR",
                message="Error interno del servidor",
                details={"type": type(exc).__name__} if settings.environment != "production" else None,
            ).model_dump(mode="json"),
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        """Maneja errores de validación de datos."""
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=ErrorResponse(
                error="VALIDATION_ERROR",
                message=str(exc),
            ).model_dump(mode="json"),
        )

    # -------------------------------------------------------------------------
    # Routers
    # -------------------------------------------------------------------------
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(ean_router, prefix="/api/v1")
    app.include_router(product_router, prefix="/api/v1")

    # -------------------------------------------------------------------------
    # Root Endpoint
    # -------------------------------------------------------------------------
    @app.get("/", include_in_schema=False)
    async def root():
        """Redirect to docs."""
        return {
            "service": "Deyappa Moderation API",
            "version": __version__,
            "docs": "/docs",
        }

    return app


# Crear instancia de la aplicación
app = create_app()


# =============================================================================
# ENTRY POINT (para uvicorn)
# =============================================================================

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
