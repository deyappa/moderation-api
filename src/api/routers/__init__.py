"""Routers de la API de moderación."""

from src.api.routers.ean import router as ean_router
from src.api.routers.health import router as health_router
from src.api.routers.product import router as product_router

__all__ = ["ean_router", "health_router", "product_router"]
