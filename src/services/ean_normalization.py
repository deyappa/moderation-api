"""
Servicio de normalización y validación de códigos EAN
Lógica extraída del notebook original
"""
import re
from typing import Optional

import pandas as pd

from src.config.logger import logger
from src.models.domain_models import EANValidation


class EANNormalizationService:
    """Servicio para normalizar y validar códigos EAN"""

    @staticmethod
    def clean_ean_string(ean_raw: Optional[str]) -> str:
        """Limpia el string EAN dejando solo dígitos"""
        if ean_raw is None:
            return ""
        return re.sub(r"\D", "", str(ean_raw).strip())

    @staticmethod
    def gs1_check_digit(number_str: str) -> int:
        """Calcula el dígito verificador estándar GS1"""
        try:
            digits = [int(d) for d in number_str]
            total = 0
            for i, d in enumerate(reversed(digits)):
                total += d * 3 if i % 2 == 0 else d
            return (10 - (total % 10)) % 10
        except:
            return -1

    def validate_ean13(self, ean: str) -> bool:
        """Valida EAN-13"""
        e = self.clean_ean_string(ean)
        if len(e) != 13:
            return False
        return self.gs1_check_digit(e[:-1]) == int(e[-1])

    def validate_ean8(self, ean: str) -> bool:
        """Valida EAN-8"""
        e = self.clean_ean_string(ean)
        if len(e) != 8:
            return False
        return self.gs1_check_digit(e[:-1]) == int(e[-1])

    def validate_upca(self, ean: str) -> bool:
        """Valida UPC-A"""
        e = self.clean_ean_string(ean)
        if len(e) != 12:
            return False
        return self.gs1_check_digit(e[:-1]) == int(e[-1])

    def validate_itf14(self, ean: str) -> bool:
        """Valida ITF-14"""
        e = self.clean_ean_string(ean)
        if len(e) != 14:
            return False
        return self.gs1_check_digit(e[:-1]) == int(e[-1])

    def normalize_ean(self, ean_raw: str) -> Optional[str]:
        """
        Normaliza un código EAN aplicando todas las reglas de corrección

        Args:
            ean_raw: EAN original del OCR

        Returns:
            EAN normalizado o None si es inválido
        """
        e = self.clean_ean_string(ean_raw)
        if not e or len(e) < 7:
            return None

        # Excepciones de códigos internos
        if e.startswith("000000"):
            return None

        if e.lstrip("0").startswith("5"):  # PLU interno
            return None

        # Reglas de truncado

        # CASO 14 -> 13 (1 cero inicial)
        if len(e) == 14 and e.startswith("0") and e[1] != "0":
            possible = e[1:]
            if self.validate_ean13(possible):
                return possible

        # CASO 13 -> 8 (5 ceros iniciales)
        if len(e) == 13 and e.startswith("00000") and e[5] != "0":
            possible = e[5:]
            if self.validate_ean8(possible):
                return possible

        # Validación directa
        if self.validate_ean13(e):
            return e
        if self.validate_ean8(e):
            return e
        if self.validate_upca(e):
            return e
        if self.validate_itf14(e):
            return e

        # Corrección de errores OCR
        # Recuperar 779 si leyó 79
        if len(e) == 12 and e.startswith("79"):
            possible = "7" + e
            if self.validate_ean13(possible):
                return possible

        # Agregar check digit si faltaba
        if len(e) == 12 and e.startswith("779"):
            return e + str(self.gs1_check_digit(e))

        return None

    def process_eans_from_tickets(self, tickets_df: pd.DataFrame) -> pd.DataFrame:
        """
        Procesa y normaliza EANs desde tickets

        Args:
            tickets_df: DataFrame con tickets y JSON textract

        Returns:
            DataFrame con EANs normalizados
        """
        logger.info("🏷️ Normalizando códigos EAN...")

        def parse_json_safe(x):
            try:
                import json

                return json.loads(x)
            except:
                return None

        def extract_items(json_obj):
            if not json_obj or "productos" not in json_obj:
                return []

            items = []
            for item in json_obj["productos"]:
                ean_raw = item.get("ean")
                cant_raw = item.get("cantidad")

                try:
                    cantidad = float(str(cant_raw).replace(",", ".")) if cant_raw else 1.0
                except:
                    cantidad = 1.0

                ean_norm = self.normalize_ean(ean_raw)

                items.append(
                    {
                        "ean_original": str(ean_raw),
                        "ean": ean_norm,
                        "cantidad": cantidad,
                        "ean_valido": ean_norm is not None,
                    }
                )
            return items

        # Verificar que la columna textractMappedToVertexFormat existe
        if "textractMappedToVertexFormat" not in tickets_df.columns:
            logger.warning("⚠️ No se encontró columna textractMappedToVertexFormat")
            return pd.DataFrame(columns=["ticketId", "creationDateOnly", "ean_original", "ean", "cantidad", "ean_valido"])

        # Procesar solo tickets con datos de textract
        tickets_with_textract = tickets_df[tickets_df["textractMappedToVertexFormat"].notna()].copy()

        if tickets_with_textract.empty:
            logger.warning("⚠️ Ningún ticket tiene datos textract para extraer EANs")
            return pd.DataFrame(columns=["ticketId", "creationDateOnly", "ean_original", "ean", "cantidad", "ean_valido"])

        tickets_with_textract["json"] = tickets_with_textract["textractMappedToVertexFormat"].apply(parse_json_safe)
        tickets_with_textract["items"] = tickets_with_textract["json"].apply(extract_items)

        # Explotar items
        df_ean = tickets_with_textract[tickets_with_textract["items"].str.len() > 0].copy()

        if df_ean.empty:
            logger.warning("⚠️ No se encontraron productos con EAN en los tickets")
            return pd.DataFrame(columns=["ticketId", "creationDateOnly", "ean_original", "ean", "cantidad", "ean_valido"])

        df_ean = df_ean.explode("items")

        df_ean["ean_original"] = df_ean["items"].apply(lambda x: x["ean_original"])
        df_ean["ean"] = df_ean["items"].apply(lambda x: x["ean"])
        df_ean["cantidad"] = df_ean["items"].apply(lambda x: x["cantidad"])
        df_ean["ean_valido"] = df_ean["items"].apply(lambda x: x["ean_valido"])

        # Usar 'id' si 'ticketId' no existe (estructura aplanada de bills)
        ticket_id_col = "ticketId" if "ticketId" in df_ean.columns else "id"

        # Seleccionar columnas disponibles
        result_columns = [ticket_id_col, "creationDateOnly", "ean_original", "ean", "cantidad", "ean_valido"]
        available_columns = [col for col in result_columns if col in df_ean.columns]

        df_ean = df_ean[available_columns].reset_index(drop=True)

        # Renombrar 'id' a 'ticketId' para consistencia
        if ticket_id_col == "id":
            df_ean = df_ean.rename(columns={"id": "ticketId"})

        logger.info(f"✅ Procesados {len(df_ean)} EANs ({df_ean['ean_valido'].sum()} válidos)")

        return df_ean

    def normalize_eans_in_items_df(self, items_df: pd.DataFrame) -> pd.DataFrame:
        """
        Normaliza los EANs que ya vienen en items_df (desde DynamoDB).

        Esta función se usa cuando los items ya tienen el campo 'ean' directamente,
        evitando el merge con eans_df que causaba producto cartesiano.

        Args:
            items_df: DataFrame con items que ya tienen columna 'ean'

        Returns:
            DataFrame con columnas 'ean_normalized' y 'ean_valido' agregadas
        """
        if "ean" not in items_df.columns:
            logger.warning("⚠️ items_df no tiene columna 'ean', no se puede normalizar")
            items_df["ean_normalized"] = None
            items_df["ean_valido"] = False
            return items_df

        logger.info(f"🏷️ Normalizando {len(items_df)} EANs in-place...")

        # Normalizar cada EAN
        items_df = items_df.copy()
        items_df["ean_original"] = items_df["ean"].astype(str)
        items_df["ean_normalized"] = items_df["ean"].apply(
            lambda x: self.normalize_ean(str(x)) if pd.notna(x) and str(x).strip() else None
        )
        items_df["ean_valido"] = items_df["ean_normalized"].notna()

        # Usar cantidad del item si existe, sino 1
        if "quantitySold" in items_df.columns:
            items_df["cantidad"] = items_df["quantitySold"].fillna(1).astype(float)
        elif "cantidad" not in items_df.columns:
            items_df["cantidad"] = 1.0

        valid_count = items_df["ean_valido"].sum()
        logger.info(f"✅ Normalizados {len(items_df)} EANs ({valid_count} válidos)")

        return items_df
