"""
Modelos de dominio (Pydantic) para validación de datos
"""
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class Product(BaseModel):
    """Producto detectado en ticket"""

    nombre: str
    cantidad: float = 1.0
    precio: Optional[float] = None
    total: Optional[float] = None
    ean: Optional[str] = None


class Ticket(BaseModel):
    """Ticket/Factura de compra"""

    ticket_id: str
    user_id: Optional[str] = None
    cuit: str
    nombre_comercio: str
    punto_de_venta: Optional[str] = None
    numero_de_ticket: Optional[str] = None
    fecha: str
    hora: Optional[str] = None
    total: Optional[float] = None
    productos: List[Product] = Field(default_factory=list)

    # Metadata
    creation_date_only: Optional[str] = None
    textract_data: Optional[Dict[str, Any]] = None


class Duplicate(BaseModel):
    """Duplicado detectado"""

    ticket_id: str
    duplicate_of: str
    similarity_score: float
    reason: str  # 'by_keys', 'by_products', 'by_total'
    confidence: float

    # Detalles para comparación
    ticket_data: Optional[Dict[str, Any]] = None
    original_data: Optional[Dict[str, Any]] = None


class EANValidation(BaseModel):
    """Validación de código EAN"""

    ean_original: str
    ean_normalized: Optional[str] = None
    is_valid: bool
    validation_type: Optional[str] = None  # EAN13, EAN8, UPCA, ITF14
    error_message: Optional[str] = None

    # Producto asociado (si se encuentra)
    product_id: Optional[str] = None
    product_name: Optional[str] = None
    brand_id: Optional[str] = None
    confidence: Optional[float] = None
