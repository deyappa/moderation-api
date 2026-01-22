"""
Servicio especializado para matching de productos de Buenos Días
"""
from typing import Optional, Dict, List
import pandas as pd
from rapidfuzz import fuzz

from src.config.logger import logger
from src.config.settings import settings
from src.services.embedding_service import EmbeddingService


class BuenosDiasService:
    """
    Servicio especializado para Buenos Días supermercado

    Características:
    - Catálogo específico en Excel
    - Reglas de matching especiales
    - Normalización de nombres de productos
    """

    def __init__(self, embedding_service: Optional[EmbeddingService] = None):
        self.embedding_service = embedding_service or EmbeddingService()
        self.buenos_dias_cuit = settings.buenos_dias_cuit
        self._catalog: Optional[pd.DataFrame] = None

    def _load_catalog(self) -> pd.DataFrame:
        """
        Carga catálogo de Buenos Días desde S3

        Returns:
            DataFrame con catálogo
        """
        if self._catalog is None:
            logger.info("📚 Cargando catálogo Buenos Días...")
            catalog = self.embedding_service.get_buenos_dias_catalog()

            if catalog is None or catalog.empty:
                logger.warning("⚠️  No se pudo cargar catálogo Buenos Días")
                self._catalog = pd.DataFrame()
            else:
                # Normalizar nombres de columnas (puede variar según el Excel)
                catalog.columns = catalog.columns.str.lower().str.strip()

                # Asegurar que existan columnas necesarias
                required_cols = ["ean", "nombre"]
                missing_cols = [col for col in required_cols if col not in catalog.columns]

                if missing_cols:
                    logger.warning(f"⚠️  Columnas faltantes en catálogo: {missing_cols}")
                    # Intentar mapear nombres alternativos
                    col_mapping = {
                        "ean13": "ean",
                        "codigo": "ean",
                        "producto": "nombre",
                        "descripcion": "nombre",
                        "description": "nombre",
                    }

                    for alt_col, standard_col in col_mapping.items():
                        if alt_col in catalog.columns and standard_col in missing_cols:
                            catalog[standard_col] = catalog[alt_col]

                self._catalog = catalog
                logger.info(f"   ✅ Catálogo Buenos Días cargado: {len(catalog)} productos")

        return self._catalog

    def is_buenos_dias_ticket(self, ticket: Dict) -> bool:
        """
        Verifica si un ticket pertenece a Buenos Días

        Args:
            ticket: Dict con información del ticket (debe tener 'cuit')

        Returns:
            True si es de Buenos Días
        """
        ticket_cuit = ticket.get("cuit", "")
        return str(ticket_cuit).strip() == self.buenos_dias_cuit

    def _normalize_product_name(self, name: str) -> str:
        """
        Normaliza nombre de producto para mejor matching

        Args:
            name: Nombre original

        Returns:
            Nombre normalizado
        """
        if not name or pd.isna(name):
            return ""

        name = str(name).lower().strip()

        # Remover caracteres especiales comunes
        replacements = {
            "x": "por",
            " kg": " kilo",
            " gr": " gramos",
            " lt": " litros",
            " ml": " mililitros",
        }

        for old, new in replacements.items():
            name = name.replace(old, new)

        # Remover múltiples espacios
        name = " ".join(name.split())

        return name

    def match_by_ean(self, ean: str) -> Optional[Dict]:
        """
        Busca producto en catálogo Buenos Días por EAN

        Args:
            ean: EAN normalizado

        Returns:
            Dict con información del producto o None
        """
        catalog = self._load_catalog()

        if catalog.empty or "ean" not in catalog.columns:
            return None

        # Normalizar EAN del catálogo
        catalog["ean_norm"] = catalog["ean"].astype(str).str.strip()

        matches = catalog[catalog["ean_norm"] == str(ean).strip()]

        if matches.empty:
            return None

        match = matches.iloc[0]

        return {
            "product_id": match.get("product_id", match.get("codigo", match.get("id", None))),
            "product_name": match.get("nombre", "N/A"),
            "brand": match.get("marca", match.get("brand", "Buenos Días")),
            "ean": ean,
            "category": match.get("categoria", match.get("category", None)),
            "price": match.get("precio", match.get("price", None)),
            "match_method": "buenos_dias_ean",
            "match_confidence": 100,
            "match_score": 1.0,
        }

    def match_by_name(self, product_name: str, min_score: int = 80) -> Optional[Dict]:
        """
        Busca producto en catálogo Buenos Días por nombre (fuzzy)

        Args:
            product_name: Nombre del producto
            min_score: Score mínimo (0-100) para considerar match

        Returns:
            Dict con información del producto o None
        """
        catalog = self._load_catalog()

        if catalog.empty or "nombre" not in catalog.columns:
            return None

        # Normalizar nombre de búsqueda
        search_name = self._normalize_product_name(product_name)

        # Calcular similitud con cada producto
        catalog = catalog.copy()
        catalog["nombre_norm"] = catalog["nombre"].apply(self._normalize_product_name)

        catalog["fuzzy_score"] = catalog["nombre_norm"].apply(
            lambda x: fuzz.token_set_ratio(search_name, x)
        )

        # Obtener mejor match
        best_match = catalog.nlargest(1, "fuzzy_score").iloc[0]

        if best_match["fuzzy_score"] < min_score:
            return None

        return {
            "product_id": best_match.get(
                "product_id", best_match.get("codigo", best_match.get("id", None))
            ),
            "product_name": best_match.get("nombre", "N/A"),
            "brand": best_match.get("marca", best_match.get("brand", "Buenos Días")),
            "ean": best_match.get("ean", None),
            "category": best_match.get("categoria", best_match.get("category", None)),
            "price": best_match.get("precio", best_match.get("price", None)),
            "match_method": "buenos_dias_fuzzy",
            "match_confidence": int(best_match["fuzzy_score"]),
            "match_score": best_match["fuzzy_score"] / 100.0,
        }

    def match_product(self, ean: Optional[str], product_name: str) -> Optional[Dict]:
        """
        Matching inteligente para Buenos Días:
        1. Por EAN (si disponible)
        2. Por nombre fuzzy

        Args:
            ean: EAN normalizado
            product_name: Nombre del producto

        Returns:
            Dict con información del match o None
        """
        # Método 1: Por EAN
        if ean and pd.notna(ean) and str(ean).strip():
            match = self.match_by_ean(str(ean).strip())
            if match:
                return match

        # Método 2: Por nombre
        if product_name and pd.notna(product_name):
            match = self.match_by_name(product_name)
            if match:
                return match

        return None

    def match_products_batch(self, items_df: pd.DataFrame) -> pd.DataFrame:
        """
        Hace matching para un batch de productos de Buenos Días

        Args:
            items_df: DataFrame con items (debe tener ean, product_name)

        Returns:
            DataFrame con resultados del matching
        """
        results = []

        name_col = "product_name" if "product_name" in items_df.columns else "nombre"
        ean_col = "ean" if "ean" in items_df.columns else "ean_normalized"

        for idx, row in items_df.iterrows():
            ean = row.get(ean_col, None)
            product_name = row.get(name_col, "")

            match = self.match_product(ean, product_name)

            result = {
                "original_index": idx,
                "input_ean": ean,
                "input_name": product_name,
            }

            if match:
                result.update(
                    {
                        "matched": True,
                        "product_id": match["product_id"],
                        "matched_name": match["product_name"],
                        "matched_brand": match["brand"],
                        "matched_ean": match["ean"],
                        "category": match.get("category"),
                        "price": match.get("price"),
                        "match_method": match["match_method"],
                        "match_confidence": match["match_confidence"],
                        "match_score": match["match_score"],
                    }
                )
            else:
                result.update(
                    {
                        "matched": False,
                        "product_id": None,
                        "matched_name": None,
                        "matched_brand": None,
                        "matched_ean": None,
                        "category": None,
                        "price": None,
                        "match_method": None,
                        "match_confidence": 0,
                        "match_score": 0.0,
                    }
                )

            results.append(result)

        return pd.DataFrame(results)

    def get_catalog_stats(self) -> Dict:
        """
        Obtiene estadísticas del catálogo Buenos Días

        Returns:
            Dict con estadísticas
        """
        catalog = self._load_catalog()

        if catalog.empty:
            return {"loaded": False, "total_products": 0}

        stats = {
            "loaded": True,
            "total_products": len(catalog),
            "columns": list(catalog.columns),
        }

        # Estadísticas adicionales si existen las columnas
        if "categoria" in catalog.columns or "category" in catalog.columns:
            cat_col = "categoria" if "categoria" in catalog.columns else "category"
            stats["categories"] = catalog[cat_col].nunique()

        if "marca" in catalog.columns or "brand" in catalog.columns:
            brand_col = "marca" if "marca" in catalog.columns else "brand"
            stats["brands"] = catalog[brand_col].nunique()

        if "ean" in catalog.columns:
            stats["products_with_ean"] = catalog["ean"].notna().sum()

        return stats
