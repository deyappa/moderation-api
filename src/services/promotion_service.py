"""
Servicio de aplicación de promociones.

Lógica basada en el notebook original (moderacion-deyappa):
- BYBRAND: Aplica a todos los productos de una marca
- BYUNIT: Aplica a productos específicos por EAN
"""
from typing import Dict, List, Optional
import pandas as pd
from rapidfuzz import fuzz

from src.config.logger import logger


class PromotionService:
    """Servicio para aplicar promociones a productos"""

    def __init__(self):
        pass

    def apply_promotions(
        self, matched_products_df: pd.DataFrame, promotions_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Aplica promociones a productos matched.

        Lógica (basada en notebook original):
        1. BYBRAND: Si promotion.name/description == matched_brand → aplicar
        2. BYUNIT: Si EAN está en listOfProducts → aplicar

        Args:
            matched_products_df: DataFrame con productos matched (debe tener 'matched_brand')
            promotions_df: DataFrame con promociones activas (debe tener 'type', 'name', 'amount')

        Returns:
            DataFrame con columnas adicionales: promotion_id, promotion_amount, brandID
        """
        logger.info(f"🎁 Aplicando promociones a {len(matched_products_df)} productos...")
        logger.info(f"   📋 Promociones disponibles: {len(promotions_df)}")

        if promotions_df.empty:
            logger.warning("⚠️  No hay promociones activas")
            result = matched_products_df.copy()
            result["promotion_id"] = None
            result["promotion_amount"] = 0.0
            result["promotion_brandID"] = None
            return result

        # Preparar DataFrames
        result = matched_products_df.copy()
        result["promotion_id"] = None
        result["promotion_amount"] = 0.0
        result["promotion_brandID"] = None

        # Separar promociones por tipo
        bybrand_promos = promotions_df[promotions_df["type"] == "BYBRAND"].copy()
        byunit_promos = promotions_df[promotions_df["type"] == "BYUNIT"].copy()

        logger.info(f"   🏷️  Promociones BYBRAND: {len(bybrand_promos)}")
        logger.info(f"   📦 Promociones BYUNIT: {len(byunit_promos)}")

        # Expandir listOfProducts para BYUNIT
        byunit_promos = self._expand_promotions(byunit_promos)

        # =============================================
        # 1) MATCHING POR MARCA (BYBRAND)
        # =============================================
        bybrand_applied = 0
        if not bybrand_promos.empty and "matched_brand" in result.columns:
            # Crear lookup de marca -> promoción (normalizado)
            # Convertir a dict para evitar problemas con Series de pandas
            brand_promo_map = {}
            for _, promo in bybrand_promos.iterrows():
                promo_dict = promo.to_dict()
                # Usar name o description como nombre de marca
                promo_brand = promo_dict.get("name") or promo_dict.get("description") or ""
                if promo_brand and not pd.isna(promo_brand):
                    brand_key = self._normalize_brand_name(str(promo_brand))
                    if brand_key not in brand_promo_map:
                        brand_promo_map[brand_key] = promo_dict

            logger.info(f"   🗺️  Marcas con promoción BYBRAND: {list(brand_promo_map.keys())[:10]}...")

            # Aplicar promociones por marca
            for idx in result.index:
                if result.at[idx, "promotion_id"] is not None:
                    continue  # Ya tiene promoción

                matched_brand = result.at[idx, "matched_brand"]
                if not matched_brand or pd.isna(matched_brand):
                    continue

                brand_key = self._normalize_brand_name(str(matched_brand))

                # Buscar match exacto primero
                if brand_key in brand_promo_map:
                    promo = brand_promo_map[brand_key]
                    result.at[idx, "promotion_id"] = promo.get("promotion_id") or promo.get("SK")
                    result.at[idx, "promotion_amount"] = float(promo.get("amount") or 0)
                    result.at[idx, "promotion_brandID"] = promo.get("brandID")
                    bybrand_applied += 1
                else:
                    # Buscar match fuzzy (>= 85% similitud)
                    best_match = None
                    best_score = 0
                    for promo_key, promo in brand_promo_map.items():
                        score = fuzz.ratio(brand_key, promo_key)
                        if score >= 85 and score > best_score:
                            best_score = score
                            best_match = promo

                    if best_match is not None:
                        result.at[idx, "promotion_id"] = best_match.get("promotion_id") or best_match.get("SK")
                        result.at[idx, "promotion_amount"] = float(best_match.get("amount") or 0)
                        result.at[idx, "promotion_brandID"] = best_match.get("brandID")
                        bybrand_applied += 1

        logger.info(f"   ✅ BYBRAND aplicadas: {bybrand_applied}")

        # =============================================
        # 2) MATCHING POR EAN (BYUNIT)
        # =============================================
        byunit_applied = 0
        ean_col = self._find_ean_column(result)

        if not byunit_promos.empty and ean_col:
            # Crear lookup de EAN -> promoción
            # Convertir a dict para evitar problemas con Series de pandas
            ean_promo_map = {}
            for _, promo in byunit_promos.iterrows():
                promo_dict = promo.to_dict()
                eligible_eans = promo_dict.get("listOfProducts", [])
                if isinstance(eligible_eans, str):
                    try:
                        import json
                        eligible_eans = json.loads(eligible_eans)
                    except:
                        eligible_eans = [eligible_eans] if eligible_eans else []

                if not isinstance(eligible_eans, list):
                    eligible_eans = []

                for ean in eligible_eans:
                    ean_str = str(ean).strip()
                    if ean_str and ean_str != "none":
                        if ean_str not in ean_promo_map:
                            ean_promo_map[ean_str] = promo_dict

            logger.info(f"   🔢 EANs con promoción BYUNIT: {len(ean_promo_map)}")

            # Aplicar promociones por EAN
            for idx in result.index:
                if result.at[idx, "promotion_id"] is not None:
                    continue  # Ya tiene promoción (BYBRAND)

                ean = result.at[idx, ean_col]
                if not ean or pd.isna(ean):
                    continue

                ean_str = str(ean).strip()
                if ean_str in ean_promo_map:
                    promo = ean_promo_map[ean_str]
                    result.at[idx, "promotion_id"] = promo.get("promotion_id") or promo.get("SK")
                    result.at[idx, "promotion_amount"] = float(promo.get("amount") or 0)
                    result.at[idx, "promotion_brandID"] = promo.get("brandID")
                    byunit_applied += 1

        logger.info(f"   ✅ BYUNIT aplicadas: {byunit_applied}")

        # =============================================
        # ESTADÍSTICAS FINALES
        # =============================================
        with_promo = result[result["promotion_id"].notna()]
        total_applied = len(with_promo)
        total_amount = with_promo["promotion_amount"].sum() if total_applied > 0 else 0

        logger.info(f"✅ Total promociones aplicadas: {total_applied}")
        logger.info(f"💰 Total en cashback: ${total_amount:,.2f}")

        return result

    def _normalize_brand_name(self, name: str) -> str:
        """Normaliza nombre de marca para comparación."""
        if not name:
            return ""
        import unicodedata
        # Remover acentos
        name = unicodedata.normalize("NFD", name)
        name = "".join(c for c in name if unicodedata.category(c) != "Mn")
        # Lowercase y strip
        return name.lower().strip()

    def _find_ean_column(self, df: pd.DataFrame) -> Optional[str]:
        """Encuentra la columna de EAN en el DataFrame."""
        possible_cols = ["ean_normalized", "ean", "matched_ean", "ean_original", "EAN"]
        for col in possible_cols:
            if col in df.columns:
                return col
        return None

    def apply_business_limits(
        self,
        products_df: pd.DataFrame,
        max_products_per_brand: int = 5,
        max_tickets_per_user_day: int = 3,
    ) -> pd.DataFrame:
        """
        Aplica límites de negocio

        Args:
            products_df: DataFrame con productos
            max_products_per_brand: Máximo de productos por marca por ticket
            max_tickets_per_user_day: Máximo de tickets por usuario por día

        Returns:
            DataFrame filtrado con límites aplicados
        """
        logger.info("🚦 Aplicando límites de negocio...")

        result = products_df.copy()
        initial_count = len(result)

        # Límite 1: Máximo X productos por marca por ticket
        if "brand_id" in result.columns and "ticket_id" in result.columns:
            result["row_num"] = result.groupby(["ticket_id", "brand_id"]).cumcount() + 1
            result = result[result["row_num"] <= max_products_per_brand]
            result = result.drop("row_num", axis=1)

            removed_brand = initial_count - len(result)
            if removed_brand > 0:
                logger.info(f"   Removidos {removed_brand} items por límite de marca")

        # Límite 2: Máximo X tickets por usuario por día
        if "user_id" in result.columns and "ticket_id" in result.columns:
            # Contar tickets únicos por usuario
            tickets_per_user = result.groupby("user_id")["ticket_id"].nunique()
            users_over_limit = tickets_per_user[tickets_per_user > max_tickets_per_user_day].index

            if len(users_over_limit) > 0:
                # Para usuarios que exceden el límite, solo mantener los primeros X tickets
                for user_id in users_over_limit:
                    user_tickets = result[result["user_id"] == user_id]["ticket_id"].unique()
                    tickets_to_keep = user_tickets[:max_tickets_per_user_day]
                    result = result[
                        (result["user_id"] != user_id) | (result["ticket_id"].isin(tickets_to_keep))
                    ]

                removed_user = initial_count - len(result)
                logger.info(f"   Removidos {removed_user} items por límite de tickets/usuario")

        final_count = len(result)
        total_removed = initial_count - final_count

        logger.info(f"✅ Límites aplicados: {total_removed} items removidos de {initial_count}")

        return result

    def _expand_promotions(self, promotions_df: pd.DataFrame) -> pd.DataFrame:
        """
        Expande el campo listOfProducts de promociones

        Args:
            promotions_df: DataFrame con promociones

        Returns:
            DataFrame con productos expandidos
        """
        result = promotions_df.copy()

        # Si listOfProducts es string JSON, parsear
        if "listOfProducts" in result.columns:

            def parse_list(x):
                if isinstance(x, str):
                    import json

                    try:
                        return json.loads(x)
                    except:
                        return []
                return x if isinstance(x, list) else []

            result["listOfProducts"] = result["listOfProducts"].apply(parse_list)

        return result
