"""
Servicio de detección de duplicados
Lógica extraída del notebook original
"""
from datetime import datetime, timedelta
from typing import List, Tuple, Dict, Any
from collections import defaultdict

import pandas as pd
from rapidfuzz import fuzz
from tqdm import tqdm

from src.config.logger import logger
from src.config.settings import settings
from src.models.domain_models import Ticket, Duplicate


class DuplicateDetectionService:
    """Servicio para detectar tickets duplicados"""

    def __init__(
        self, threshold_products: int = None, threshold_keys: int = None, validate_date: bool = None
    ):
        self.threshold_products = threshold_products or settings.duplicate_threshold_products
        self.threshold_keys = threshold_keys or settings.duplicate_threshold_keys
        self.validate_date = validate_date if validate_date is not None else settings.validate_date

    def process_tickets(self, tickets_df: pd.DataFrame) -> pd.DataFrame:
        """
        Procesa tickets y detecta duplicados

        Args:
            tickets_df: DataFrame con columnas ticketId, textractMappedToVertexFormat

        Returns:
            DataFrame con resultados de moderación
        """
        logger.info(f"🔧 Procesando {len(tickets_df)} tickets para detectar duplicados...")

        # Convertir a formato dict
        raw_tickets, skipped_tickets = self._prepare_tickets(tickets_df)

        # Si no hay tickets con datos de textract, retornar los omitidos como "sin_verificar"
        if not raw_tickets:
            logger.warning(
                f"⚠️ Ningún ticket tiene datos textract. "
                f"Marcando {len(skipped_tickets)} tickets como 'sin_verificar'"
            )
            results = []
            for ticket_row in skipped_tickets:
                results.append(
                    {
                        "ticketId": ticket_row.get("ticketId", ticket_row.get("id", "")),
                        "numeroDeTicket": ticket_row.get("numeroDeTicket", "-"),
                        "estado": "sin_verificar",
                        "motivo": "sin datos textract para verificación",
                        "duplicadoDe": "-",
                        "similitud": "-",
                        "fecha": ticket_row.get("creationDateOnly", ""),
                        "cuit": ticket_row.get("cuit", ""),
                        "nombreComercio": ticket_row.get("nombreComercio", ""),
                    }
                )
            df_results = pd.DataFrame(results)
            logger.info(f"✅ Procesamiento completado: {len(df_results)} tickets sin verificar")
            return df_results

        # Filtrar por fecha
        valid_tickets, discarded, moderation = self._filter_by_date(raw_tickets)

        # Agrupar por CUIT + PV
        grouped = self._group_by_cuit_pv(valid_tickets)

        # Detectar duplicados
        results = self._detect_duplicates(grouped)

        # Agregar descartados
        for ticket, status, reason in discarded:
            results.append(
                {
                    "ticketId": ticket.get("ticketId", ""),
                    "numeroDeTicket": ticket.get("numeroDeTicket", ""),
                    "estado": status,
                    "motivo": reason,
                    "duplicadoDe": "-",
                    "similitud": "-",
                    "fecha": ticket.get("fecha", ""),
                    "cuit": ticket.get("cuit", ""),
                    "nombreComercio": ticket.get("nombreComercio", ""),
                }
            )

        # Agregar tickets sin textract como "sin_verificar"
        for ticket_row in skipped_tickets:
            results.append(
                {
                    "ticketId": ticket_row.get("ticketId", ticket_row.get("id", "")),
                    "numeroDeTicket": ticket_row.get("numeroDeTicket", "-"),
                    "estado": "sin_verificar",
                    "motivo": "sin datos textract",
                    "duplicadoDe": "-",
                    "similitud": "-",
                    "fecha": ticket_row.get("creationDateOnly", ""),
                    "cuit": ticket_row.get("cuit", ""),
                    "nombreComercio": ticket_row.get("nombreComercio", ""),
                }
            )

        df_results = pd.DataFrame(results)
        logger.info(f"✅ Procesamiento completado: {len(df_results)} resultados")

        return df_results

    def _prepare_tickets(self, tickets_df: pd.DataFrame) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Prepara tickets para procesamiento

        Returns:
            Tuple de (tickets_con_textract, tickets_sin_textract)
        """
        import json

        raw_tickets = []
        skipped_tickets = []

        for _, row in tickets_df.iterrows():
            row_dict = row.to_dict()

            # Verificar que el campo existe y no es nulo
            textract_data = row.get("textractMappedToVertexFormat")
            if not textract_data or pd.isna(textract_data):
                skipped_tickets.append(row_dict)
                continue

            try:
                ticket_data = json.loads(textract_data)
                ticket_data["ticketId"] = row.get("ticketId", row.get("id", ""))
                raw_tickets.append(ticket_data)
            except (json.JSONDecodeError, TypeError) as e:
                logger.warning(f"Error parseando ticket {row.get('ticketId')}: {e}")
                skipped_tickets.append(row_dict)

        if skipped_tickets:
            logger.info(f"⏭️ {len(skipped_tickets)} tickets sin datos textract procesados")

        return raw_tickets, skipped_tickets

    def _filter_by_date(self, tickets: List[Dict]) -> Tuple[List[Tuple], List[Tuple], List[Tuple]]:
        """Filtra tickets por fecha"""
        if not self.validate_date:
            return [(t, "válido", "-") for t in tickets], [], []

        today = datetime.today().date()
        yesterday = today - timedelta(days=1)
        valid, discarded, moderation = [], [], []

        for ticket in tickets:
            fecha_str = ticket.get("fecha", "")
            try:
                fecha_ticket = datetime.strptime(fecha_str, "%d/%m/%Y").date()
                if fecha_ticket in [today, yesterday]:
                    valid.append((ticket, "válido", "-"))
                else:
                    discarded.append((ticket, "descartado", "fecha fuera de rango"))
            except:
                # Fuzzy matching de fecha
                if (
                    fuzz.partial_ratio(fecha_str, today.strftime("%d/%m/%Y")) > 80
                    or fuzz.partial_ratio(fecha_str, yesterday.strftime("%d/%m/%Y")) > 80
                ):
                    moderation.append((ticket, "moderación", "fecha dudosa (OCR)"))
                else:
                    discarded.append((ticket, "descartado", "fecha inválida"))

        return valid + moderation, discarded, moderation

    def _group_by_cuit_pv(self, tickets_list: List[Tuple]) -> Dict:
        """Agrupa tickets por CUIT y Punto de Venta"""
        groups = defaultdict(lambda: defaultdict(list))

        for ticket, status, reason in tickets_list:
            cuit = ticket.get("cuit", "").strip()
            if not self._validate_cuit(cuit):
                status = "advertencia"
                reason = "CUIT inválido"

            pv = self._normalize_pv(ticket.get("puntoDeVenta", ""))
            groups[cuit][pv].append((ticket, status, reason))

        return groups

    def _detect_duplicates(self, grouped: Dict) -> List[Dict]:
        """Detecta duplicados dentro de grupos"""
        results = []
        total_groups = sum(len(grouped[cuit]) for cuit in grouped)

        with tqdm(total=total_groups, desc="🔍 Analizando grupos", ncols=80) as pbar:
            for cuit in grouped:
                for pv in grouped[cuit]:
                    group = grouped[cuit][pv]
                    local_unique = []

                    for ticket, status, reason in group:
                        is_dup, dup_of, sim = self._check_duplicate(ticket, local_unique)

                        if is_dup:
                            status = "duplicado"
                            reason = "duplicado detectado"
                        else:
                            status = "único"
                            reason = "-"
                            local_unique.append((ticket, status, reason))

                        results.append(
                            {
                                "ticketId": ticket.get("ticketId", ""),
                                "numeroDeTicket": ticket.get("numeroDeTicket", ""),
                                "estado": status,
                                "motivo": reason,
                                "duplicadoDe": dup_of,
                                "similitud": sim,
                                "fecha": ticket.get("fecha", ""),
                                "cuit": ticket.get("cuit", ""),
                                "nombreComercio": ticket.get("nombreComercio", ""),
                            }
                        )

                    pbar.update(1)

        return results

    def _check_duplicate(self, ticket: Dict, local_unique: List[Tuple]) -> Tuple[bool, str, str]:
        """Verifica si un ticket es duplicado"""
        for other, _, _ in local_unique:
            # Comparar por claves
            is_dup, score = self._compare_by_keys(ticket, other)
            if is_dup:
                return True, other.get("numeroDeTicket", "N/A"), round(score, 2)

            # Comparar por productos
            score = self._compare_by_products(ticket, other)
            if score >= self.threshold_products:
                return True, other.get("numeroDeTicket", "N/A"), round(score, 2)

        return False, "-", "-"

    def _compare_by_keys(self, t1: Dict, t2: Dict) -> Tuple[bool, float]:
        """Compara tickets por claves (número, hora, fecha)"""
        try:
            if datetime.strptime(t1["fecha"], "%d/%m/%Y") != datetime.strptime(
                t2["fecha"], "%d/%m/%Y"
            ):
                return False, 0
        except:
            return False, 0

        keys = ["numeroDeTicket", "hora"]
        similarities = []

        for key in keys:
            if key in t1 and key in t2:
                sim = fuzz.token_sort_ratio(str(t1.get(key, "")), str(t2.get(key, "")))
                similarities.append(sim)

        if not similarities:
            return False, 0

        avg_score = sum(similarities) / len(similarities)

        if avg_score == 100:
            return True, 100

        return avg_score >= self.threshold_keys, avg_score

    def _compare_by_products(self, t1: Dict, t2: Dict) -> float:
        """Compara tickets por productos"""

        def extract_products(ticket: Dict) -> List[str]:
            productos = ticket.get("productos", [])
            if len(productos) <= 4:
                return [p["nombre"] for p in productos]
            indices = [0, 1, 2, -1]
            return [productos[i]["nombre"] for i in indices if i < len(productos)]

        prods1 = " ".join(extract_products(t1))
        prods2 = " ".join(extract_products(t2))

        return fuzz.token_sort_ratio(prods1, prods2)

    @staticmethod
    def _validate_cuit(cuit: str) -> bool:
        """Valida CUIT argentino"""
        try:
            cuit = cuit.replace("-", "")
            if len(cuit) != 11 or not cuit.isdigit():
                return False

            mult = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
            suma = sum(int(cuit[i]) * mult[i] for i in range(10))
            resto = suma % 11
            verificador = 11 - resto if resto != 0 else 0

            return verificador == int(cuit[-1])
        except:
            return False

    @staticmethod
    def _normalize_pv(pv: str) -> str:
        """Normaliza punto de venta"""
        replacements = {"3": "8", "8": "8", "1": "7", "7": "7"}
        return "".join(replacements.get(c, c) for c in pv)
