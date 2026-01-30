"""
Dependency Injection para la API de moderación.

Este módulo centraliza la creación e inyección de dependencias
usando el patrón de FastAPI Depends().
"""

from functools import lru_cache
from typing import Generator, Optional

from src.config.settings import Settings, settings
from src.services.ean_normalization import EANNormalizationService
from src.services.product_matching import ProductMatchingService
from src.repositories.dynamodb_repository import DynamoDBRepository


# =============================================================================
# CONFIGURACIÓN
# =============================================================================


@lru_cache()
def get_settings() -> Settings:
    """
    Retorna la configuración de la aplicación (cacheada).

    Usar lru_cache para evitar recargar .env en cada request.
    """
    return settings


# =============================================================================
# SERVICIOS (Singleton pattern)
# =============================================================================

# Instancias singleton de servicios
_ean_service: Optional[EANNormalizationService] = None
_product_matching_service: Optional[ProductMatchingService] = None
_dynamodb_repository: Optional[DynamoDBRepository] = None


def get_ean_service() -> EANNormalizationService:
    """
    Retorna el servicio de normalización de EAN (singleton).

    El servicio es stateless, así que un singleton es seguro y eficiente.
    """
    global _ean_service
    if _ean_service is None:
        _ean_service = EANNormalizationService()
    return _ean_service


def get_product_matching_service() -> ProductMatchingService:
    """
    Retorna el servicio de matching de productos (singleton).

    Nota: Este es el servicio BÁSICO (fuzzy matching).
    No usa embeddings para mantener baja latencia.
    """
    global _product_matching_service
    if _product_matching_service is None:
        _product_matching_service = ProductMatchingService()
    return _product_matching_service


def get_dynamodb_repository() -> DynamoDBRepository:
    """
    Retorna el repositorio de DynamoDB (singleton).

    Mantiene conexión persistente a DynamoDB para mejor performance.
    """
    global _dynamodb_repository
    if _dynamodb_repository is None:
        _dynamodb_repository = DynamoDBRepository()
    return _dynamodb_repository


# =============================================================================
# CATÁLOGOS (Con cache)
# =============================================================================

# Cache del catálogo de marcas
_brands_catalog: Optional[list[dict]] = None
_brands_catalog_loaded: bool = False


def get_brands_catalog() -> list[dict]:
    """
    Retorna el catálogo de marcas/productos (cacheado).

    El catálogo se carga una vez desde DynamoDB y se mantiene en memoria.
    Para refrescar, reiniciar la aplicación o llamar a refresh_brands_catalog().

    Returns:
        Lista de productos del catálogo
    """
    global _brands_catalog, _brands_catalog_loaded

    if not _brands_catalog_loaded:
        try:
            repo = get_dynamodb_repository()
            brands_df = repo.get_all_brands()

            if brands_df is not None and not brands_df.empty:
                _brands_catalog = brands_df.to_dict("records")
            else:
                _brands_catalog = []

            _brands_catalog_loaded = True

        except Exception as e:
            # Log error pero no fallar - retornar lista vacía
            import logging

            logging.getLogger(__name__).error(f"Error cargando catálogo: {e}")
            _brands_catalog = []

    return _brands_catalog or []


def refresh_brands_catalog() -> None:
    """
    Fuerza recarga del catálogo de marcas.

    Útil para:
    - Endpoint de admin para refrescar cache
    - Después de actualizar el catálogo en DynamoDB
    """
    global _brands_catalog, _brands_catalog_loaded
    _brands_catalog = None
    _brands_catalog_loaded = False
