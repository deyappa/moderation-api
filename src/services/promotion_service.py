"""
Servicio de aplicación de promociones
"""
from typing import Dict, List
import pandas as pd

from src.config.logger import logger


class PromotionService:
    """Servicio para aplicar promociones a productos"""

    def __init__(self):
        pass

    def apply_promotions(
        self, matched_products_df: pd.DataFrame, promotions_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Aplica promociones a productos matched

        Args:
            matched_products_df: DataFrame con productos matched
            promotions_df: DataFrame con promociones activas

        Returns:
            DataFrame con promociones aplicadas
        """
        logger.info(f"🎁 Aplicando promociones a {len(matched_products_df)} productos...")

        if promotions_df.empty:
            logger.warning("⚠️  No hay promociones activas")
            return matched_products_df

        # Expandir listOfProducts de promociones
        promo_expanded = self._expand_promotions(promotions_df)

        # Merge por EAN o productId
        result = matched_products_df.copy()
        result["promotion_id"] = None
        result["promotion_amount"] = 0.0

        # Matching por EAN
        if "ean" in result.columns and "listOfProducts" in promo_expanded.columns:
            for idx, promo in promo_expanded.iterrows():
                eligible_products = promo.get("listOfProducts", [])

                if isinstance(eligible_products, str):
                    import json

                    try:
                        eligible_products = json.loads(eligible_products)
                    except:
                        eligible_products = []

                for ean in eligible_products:
                    mask = result["ean"] == str(ean)
                    result.loc[mask, "promotion_id"] = promo.get("SK", promo.get("promotionId"))
                    result.loc[mask, "promotion_amount"] = promo.get("amount", 0)

        # Estadísticas
        with_promo = result[result["promotion_id"].notna()]
        logger.info(f"✅ Promociones aplicadas a {len(with_promo)} productos")

        if len(with_promo) > 0:
            total_amount = with_promo["promotion_amount"].sum()
            logger.info(f"💰 Total en promociones: ${total_amount:,.2f}")

        return result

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
