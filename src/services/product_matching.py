"""
Servicio de matching de productos
Versión inicial sin embeddings (se puede mejorar después)
"""
from typing import Optional, Tuple
import pandas as pd
from rapidfuzz import fuzz

from src.config.logger import logger
from src.config.settings import settings


class ProductMatchingService:
    """Servicio para hacer matching de productos por EAN o nombre"""

    def __init__(self, confidence_threshold: int = None):
        self.confidence_threshold = confidence_threshold or settings.product_match_confidence

    def match_by_ean(self, eans_df: pd.DataFrame, catalog_df: pd.DataFrame) -> pd.DataFrame:
        """
        Hace matching de productos por EAN

        Args:
            eans_df: DataFrame con EANs normalizados
            catalog_df: DataFrame con catálogo de productos

        Returns:
            DataFrame con productos matched
        """
        logger.info("🔗 Matching productos por EAN...")

        # Verificar que ambos DataFrames tengan la columna 'ean'
        if "ean" not in eans_df.columns:
            logger.warning("⚠️ eans_df no tiene columna 'ean', no se puede hacer matching por EAN")
            # Retornar eans_df con columnas de matching vacías
            result = eans_df.copy()
            result["match_confidence"] = 0
            result["match_method"] = "none"
            return result

        if "ean" not in catalog_df.columns:
            logger.warning("⚠️ catalog_df no tiene columna 'ean', no se puede hacer matching por EAN")
            # Retornar eans_df con columnas de matching vacías
            result = eans_df.copy()
            result["match_confidence"] = 0
            result["match_method"] = "none"
            return result

        # Merge por EAN
        matched = eans_df.merge(
            catalog_df, left_on="ean", right_on="ean", how="left", suffixes=("_ticket", "_catalog")
        )

        # Calcular confianza (100% si hay match exacto por EAN)
        matched["match_confidence"] = matched["ean"].notna().astype(int) * 100
        matched["match_method"] = "ean"

        valid_matches = matched[matched["match_confidence"] >= self.confidence_threshold]

        logger.info(f"✅ Matched {len(valid_matches)} productos por EAN")
        return matched

    def match_by_name(
        self, products_df: pd.DataFrame, catalog_df: pd.DataFrame, threshold: int = None
    ) -> pd.DataFrame:
        """
        Hace matching de productos por similitud de nombre (fallback)

        Args:
            products_df: DataFrame con productos del ticket
            catalog_df: DataFrame con catálogo
            threshold: Umbral mínimo de similitud

        Returns:
            DataFrame con productos matched
        """
        threshold = threshold or self.confidence_threshold
        logger.info(f"🔗 Matching productos por nombre (threshold: {threshold})...")

        results = []

        for idx, product in products_df.iterrows():
            product_name = str(product.get("nombre", product.get("name", ""))).lower()

            if not product_name:
                continue

            # Calcular similitud con cada producto del catálogo
            best_match = None
            best_score = 0

            for _, catalog_item in catalog_df.iterrows():
                catalog_name = str(
                    catalog_item.get("name", catalog_item.get("productName", ""))
                ).lower()

                if not catalog_name:
                    continue

                # Usar fuzzy matching
                score = fuzz.token_sort_ratio(product_name, catalog_name)

                if score > best_score:
                    best_score = score
                    best_match = catalog_item

            if best_match is not None and best_score >= threshold:
                result = product.to_dict()
                result["product_id"] = best_match.get("productId", best_match.get("SK"))
                result["brand_id"] = best_match.get("brandId")
                result["match_confidence"] = best_score
                result["match_method"] = "name_similarity"
                result["catalog_name"] = best_match.get("name", best_match.get("productName"))
                results.append(result)

        matched_df = pd.DataFrame(results)
        logger.info(f"✅ Matched {len(matched_df)} productos por nombre")

        return matched_df

    def match_products(
        self, tickets_df: pd.DataFrame, eans_df: pd.DataFrame, catalog_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Pipeline completo de matching

        Args:
            tickets_df: Tickets originales
            eans_df: EANs normalizados
            catalog_df: Catálogo de productos

        Returns:
            DataFrame con todos los productos matched
        """
        logger.info("🚀 Iniciando proceso de matching de productos...")

        # 1. Matching por EAN (prioritario)
        matched_ean = self.match_by_ean(eans_df, catalog_df)

        # 2. Para los que no matchearon por EAN, intentar por nombre
        no_match = matched_ean[matched_ean["match_confidence"] < self.confidence_threshold]

        if len(no_match) > 0:
            logger.info(
                f"⚠️  {len(no_match)} productos sin match por EAN, intentando por nombre..."
            )
            matched_name = self.match_by_name(no_match, catalog_df)

            # Combinar resultados
            final_matched = pd.concat(
                [
                    matched_ean[matched_ean["match_confidence"] >= self.confidence_threshold],
                    matched_name,
                ],
                ignore_index=True,
            )
        else:
            final_matched = matched_ean

        # Estadísticas
        total = len(matched_ean)
        matched_count = len(
            final_matched[final_matched["match_confidence"] >= self.confidence_threshold]
        )
        match_rate = (matched_count / total * 100) if total > 0 else 0

        logger.info(f"📊 Matching completado:")
        logger.info(f"   Total productos: {total}")
        logger.info(f"   Matched: {matched_count} ({match_rate:.1f}%)")
        logger.info(f"   Sin match: {total - matched_count}")

        return final_matched
