"""
Repository para guardar resultados de moderación en DynamoDB
"""
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
import boto3
import pandas as pd

from src.config.settings import settings
from src.config.logger import logger


def dynamodb_cast(value: Any) -> Any:
    """
    Convierte floats a Decimal recursivamente para DynamoDB.
    DynamoDB no acepta float, requiere Decimal para números decimales.
    """
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: dynamodb_cast(v) for k, v in value.items()}
    if isinstance(value, list):
        return [dynamodb_cast(v) for v in value]
    if isinstance(value, tuple):
        return [dynamodb_cast(v) for v in value]
    return value


class ModerationDynamoDBRepository:
    """Repository para tablas de moderación en DynamoDB"""

    @staticmethod
    def _safe_float(value, default: float = 0.0) -> float:
        """Convierte un valor a float de forma segura"""
        if value is None or value == "-" or value == "":
            return default
        if pd.isna(value):
            return default
        try:
            return float(value)
        except (ValueError, TypeError):
            return default

    def __init__(self):
        # Usar profile SSO si está configurado, sino usar access keys
        if settings.aws_profile:
            session = boto3.Session(
                profile_name=settings.aws_profile, region_name=settings.aws_region
            )
            self.dynamodb = session.resource("dynamodb")
        elif settings.aws_access_key_id and settings.aws_secret_access_key:
            self.dynamodb = boto3.resource(
                "dynamodb",
                region_name=settings.aws_region,
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
            )
        else:
            # Usar credenciales por defecto del sistema
            self.dynamodb = boto3.resource("dynamodb", region_name=settings.aws_region)

        self.results_table = self.dynamodb.Table(settings.dynamodb_moderation_results_table)
        self.audit_table = self.dynamodb.Table(settings.dynamodb_moderation_audit_table)
        self.batches_table = self.dynamodb.Table(settings.dynamodb_moderation_batches_table)

    def save_moderation_results(self, results_df: pd.DataFrame) -> int:
        """
        Guarda resultados de moderación en DynamoDB

        Args:
            results_df: DataFrame con resultados (debe tener columnas: ticketId, estado, etc.)

        Returns:
            Número de registros guardados
        """
        if results_df.empty:
            logger.warning("⚠️  DataFrame vacío, no hay resultados para guardar")
            return 0

        timestamp = datetime.now().isoformat()
        count = 0

        logger.info(f"💾 Guardando {len(results_df)} resultados en DynamoDB...")

        with self.results_table.batch_writer() as batch:
            for _, row in results_df.iterrows():
                try:
                    date_str = str(row.get("date", datetime.now().strftime("%Y-%m-%d")))
                    sk_value = f"RESULT#{timestamp}"
                    item = {
                        "PK": f"TICKET#{row['ticketId']}",
                        "SK": sk_value,
                        "GSI1PK": f"USER#{row.get('userId', 'unknown')}",
                        "GSI1SK": f"DATE#{date_str}",
                        # GSI2 para queries eficientes por fecha
                        "GSI2PK": f"DATE#{date_str}",
                        "GSI2SK": sk_value,
                        # Información del ticket
                        "ticketId": str(row["ticketId"]),
                        "userId": str(row.get("userId", "unknown")),
                        "date": str(row.get("date", datetime.now().strftime("%Y-%m-%d"))),
                        # Resultado de moderación
                        "status": str(row.get("estado", "unknown")),
                        "duplicate_of": str(row.get("duplicadoDe", ""))
                        if row.get("duplicadoDe") and row.get("duplicadoDe") != "-"
                        else None,
                        "similarity_score": self._safe_float(row.get("similitud", 0)),
                        "duplicate_reason": str(row.get("motivo", "")),
                        # Metadata
                        "processed_at": timestamp,
                        "processed_by": "pipeline",
                    }

                    # Limpiar None values (DynamoDB no acepta None directamente)
                    item = {k: v for k, v in item.items() if v is not None}
                    # Convertir floats a Decimal para DynamoDB
                    item = dynamodb_cast(item)

                    batch.put_item(Item=item)
                    count += 1

                except Exception as e:
                    logger.error(f"❌ Error guardando ticket {row.get('ticketId')}: {e}")

        logger.info(f"✅ Guardados {count} resultados en moderation-results")
        return count

    def save_ean_results(self, eans_df: pd.DataFrame) -> int:
        """
        Guarda resultados de normalización de EANs

        Args:
            eans_df: DataFrame con EANs normalizados

        Returns:
            Número de registros guardados
        """
        if eans_df.empty:
            logger.warning("⚠️  DataFrame vacío, no hay EANs para guardar")
            return 0

        timestamp = datetime.now().isoformat()
        count = 0

        logger.info(f"💾 Guardando {len(eans_df)} EANs normalizados en DynamoDB...")

        with self.results_table.batch_writer() as batch:
            for _, row in eans_df.iterrows():
                try:
                    date_str = str(row.get("date", datetime.now().strftime("%Y-%m-%d")))
                    sk_value = f"EAN#{timestamp}#{row.get('ean_original', 'unknown')}"
                    item = {
                        "PK": f"TICKET#{row['ticketId']}",
                        "SK": sk_value,
                        "GSI1PK": f"DATE#{date_str}",
                        "GSI1SK": f"EAN_VALID#{row.get('ean_valido', False)}",
                        # GSI2 para queries eficientes por fecha
                        "GSI2PK": f"DATE#{date_str}",
                        "GSI2SK": sk_value,
                        # Información del ticket
                        "ticketId": str(row["ticketId"]),
                        "date": date_str,
                        # EAN normalizado
                        "ean_original": str(row.get("ean_original", "")),
                        "ean_normalized": str(row.get("ean_normalizado", "")),
                        "ean_valid": bool(row.get("ean_valido", False)),
                        # Metadata
                        "processed_at": timestamp,
                        "type": "ean_normalization",
                    }

                    # Limpiar valores vacíos
                    item = {k: v for k, v in item.items() if v not in [None, "", "nan"]}
                    # Convertir floats a Decimal para DynamoDB
                    item = dynamodb_cast(item)

                    batch.put_item(Item=item)
                    count += 1

                except Exception as e:
                    logger.error(f"❌ Error guardando EAN de ticket {row.get('ticketId')}: {e}")

        logger.info(f"✅ Guardados {count} EANs en moderation-results")
        return count

    def save_batch_run(self, stats: Dict, status: str = "completed") -> str:
        """
        Guarda información de una ejecución del batch

        Args:
            stats: Estadísticas del procesamiento
            status: Estado de la ejecución ('running', 'completed', 'failed')

        Returns:
            ID del batch run
        """
        run_id = str(uuid.uuid4())
        date = stats.get("date", datetime.now().strftime("%Y-%m-%d"))

        logger.info(f"💾 Guardando batch run para {date}...")

        try:
            item = {
                "PK": f"BATCH#{date}",
                "SK": f"RUN#{run_id}",
                # Identificadores
                "runId": run_id,
                "date": date,
                # Estado de la ejecución
                "status": status,
                "started_at": stats.get("started_at", datetime.now().isoformat()),
                "completed_at": stats.get("completed_at", datetime.now().isoformat()),
                # Estadísticas de tickets
                "tickets_processed": int(stats.get("tickets_processed", 0)),
                "tickets_approved": int(stats.get("tickets_approved", 0)),
                "tickets_duplicated": int(stats.get("tickets_duplicated", 0)),
                "tickets_without_products": int(stats.get("tickets_without_products", 0)),
                # Estadísticas de EANs
                "eans_normalized": int(stats.get("eans_normalized", 0)),
                "eans_valid": int(stats.get("eans_valid", 0)),
                # Estadísticas de matching
                "products_matched": int(stats.get("products_matched", 0)),
                # Estadísticas de promociones
                "promotions_applied": int(stats.get("promotions_applied", 0)),
                "total_promotion_amount": float(stats.get("total_promotion_amount", 0)),
                # Errores (si los hubo)
                "error_message": str(stats.get("error_message"))
                if stats.get("error_message")
                else None,
            }

            # Limpiar None values
            item = {k: v for k, v in item.items() if v is not None}
            # Convertir floats a Decimal para DynamoDB
            item = dynamodb_cast(item)

            self.batches_table.put_item(Item=item)

            logger.info(f"✅ Guardado batch run {run_id} en moderation-batch-runs")
            return run_id

        except Exception as e:
            logger.error(f"❌ Error guardando batch run: {e}")
            raise

    def log_action(
        self,
        moderator_id: str,
        action: str,
        entity_type: str,
        entity_id: str,
        previous_status: Optional[str] = None,
        new_status: Optional[str] = None,
        reason: Optional[str] = None,
        details: Optional[Dict] = None,
    ):
        """
        Registra una acción de auditoría

        Args:
            moderator_id: ID del moderador (o 'pipeline' si es automático)
            action: Acción realizada (ej: 'approve_ticket', 'reject_ticket')
            entity_type: Tipo de entidad (ej: 'ticket', 'product', 'ean')
            entity_id: ID de la entidad
            previous_status: Estado anterior
            new_status: Estado nuevo
            reason: Razón del cambio
            details: Detalles adicionales
        """
        audit_id = str(uuid.uuid4())
        timestamp = datetime.now().isoformat()

        try:
            item = {
                "PK": f"AUDIT#{audit_id}",
                "SK": f"TIMESTAMP#{timestamp}",
                # Identificadores
                "auditId": audit_id,
                "timestamp": timestamp,
                # Actor
                "moderator_id": moderator_id,
                # Acción
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id,
                # Cambios
                "previous_status": previous_status,
                "new_status": new_status,
                "reason": reason,
                # Detalles adicionales
                "details": details or {},
            }

            # Limpiar None values
            item = {k: v for k, v in item.items() if v is not None}
            # Convertir floats a Decimal para DynamoDB
            item = dynamodb_cast(item)

            self.audit_table.put_item(Item=item)

        except Exception as e:
            logger.error(f"❌ Error guardando audit log: {e}")

    def get_batch_runs_by_date(self, date: str, limit: int = 10) -> List[Dict]:
        """
        Obtiene las ejecuciones de un día específico

        Args:
            date: Fecha en formato YYYY-MM-DD
            limit: Número máximo de resultados

        Returns:
            Lista de batch runs
        """
        try:
            response = self.batches_table.query(
                KeyConditionExpression="PK = :pk",
                ExpressionAttributeValues={":pk": f"BATCH#{date}"},
                Limit=limit,
                ScanIndexForward=False,  # Orden descendente (más reciente primero)
            )

            return response.get("Items", [])

        except Exception as e:
            logger.error(f"❌ Error obteniendo batch runs para {date}: {e}")
            return []

    def get_moderation_results_by_ticket(self, ticket_id: str) -> List[Dict]:
        """
        Obtiene todos los resultados de moderación de un ticket

        Args:
            ticket_id: ID del ticket

        Returns:
            Lista de resultados
        """
        try:
            response = self.results_table.query(
                KeyConditionExpression="PK = :pk",
                ExpressionAttributeValues={":pk": f"TICKET#{ticket_id}"},
                ScanIndexForward=False,  # Orden descendente (más reciente primero)
            )

            return response.get("Items", [])

        except Exception as e:
            logger.error(f"❌ Error obteniendo resultados para ticket {ticket_id}: {e}")
            return []

    def get_problematic_cases_by_date(self, date: str) -> Dict[str, List[Dict]]:
        """
        Obtiene casos problemáticos para una fecha específica

        Args:
            date: Fecha en formato YYYY-MM-DD

        Returns:
            Dict con listas de casos problemáticos por categoría:
            - no_match: Tickets sin productos matched
            - invalid_ean: EANs inválidos
            - low_confidence: Matches con baja confianza (<70%)
            - duplicates: Posibles duplicados para revisar
        """
        problematic_cases = {
            "no_match": [],
            "invalid_ean": [],
            "low_confidence": [],
            "duplicates": [],
        }

        try:
            # Usar GSI2 para queries eficientes por fecha
            # GSI2PK = DATE#YYYY-MM-DD, GSI2SK = SK (RESULT#... o EAN#...)
            response = self.results_table.query(
                IndexName="GSI2",
                KeyConditionExpression="GSI2PK = :date AND begins_with(GSI2SK, :result_prefix)",
                ExpressionAttributeValues={
                    ":date": f"DATE#{date}",
                    ":result_prefix": "RESULT#",
                },
            )

            items = response.get("Items", [])

            # Clasificar casos problemáticos
            for item in items:
                # Tickets sin match (sin product_id o producto no encontrado)
                if (
                    not item.get("product_matched_id")
                    or item.get("product_matched_id") == "NOT_FOUND"
                ):
                    problematic_cases["no_match"].append(
                        {
                            "ticket_id": item.get("ticketId"),
                            "user_id": item.get("userId"),
                            "product_name": item.get("product_name", "N/A"),
                            "ean": item.get("ean_normalized", item.get("ean_original", "N/A")),
                            "price": item.get("price", 0),
                            "date": date,
                        }
                    )

                # EANs inválidos (ean_valid = False)
                if item.get("ean_original") and not item.get("ean_valid", True):
                    problematic_cases["invalid_ean"].append(
                        {
                            "ticket_id": item.get("ticketId"),
                            "ean_original": item.get("ean_original"),
                            "ean_normalized": item.get("ean_normalized", ""),
                            "validation_error": item.get("ean_error", "Invalid EAN"),
                            "product_name": item.get("product_name", "N/A"),
                        }
                    )

                # Matches con baja confianza (<70%)
                match_confidence = item.get("match_confidence", 100)
                if item.get("product_matched_id") and match_confidence < 70:
                    problematic_cases["low_confidence"].append(
                        {
                            "ticket_id": item.get("ticketId"),
                            "product_name": item.get("product_name", "N/A"),
                            "matched_product": item.get("product_matched_name", "N/A"),
                            "matched_id": item.get("product_matched_id"),
                            "confidence": match_confidence,
                            "match_method": item.get("match_method", "unknown"),
                        }
                    )

                # Duplicados (status = 'duplicado')
                if item.get("status") == "duplicado" and item.get("duplicate_of"):
                    problematic_cases["duplicates"].append(
                        {
                            "ticket_id": item.get("ticketId"),
                            "duplicate_of": item.get("duplicate_of"),
                            "similarity_score": item.get("similarity_score", 0),
                            "reason": item.get("duplicate_reason", "Similar tickets"),
                            "cuit": item.get("cuit", "N/A"),
                            "total": item.get("total", 0),
                        }
                    )

            logger.info(f"📊 Casos problemáticos para {date}:")
            logger.info(f"   - Sin match: {len(problematic_cases['no_match'])}")
            logger.info(f"   - EANs inválidos: {len(problematic_cases['invalid_ean'])}")
            logger.info(f"   - Baja confianza: {len(problematic_cases['low_confidence'])}")
            logger.info(f"   - Duplicados: {len(problematic_cases['duplicates'])}")

            return problematic_cases

        except Exception as e:
            logger.error(f"❌ Error obteniendo casos problemáticos para {date}: {e}")
            return problematic_cases

    def get_batch_stats_by_date(self, date: str) -> Optional[Dict]:
        """
        Obtiene estadísticas del batch run más reciente para una fecha

        Args:
            date: Fecha en formato YYYY-MM-DD

        Returns:
            Dict con estadísticas o None si no hay datos
        """
        try:
            runs = self.get_batch_runs_by_date(date, limit=1)

            if not runs:
                return None

            batch = runs[0]

            return {
                "total_tickets": batch.get("tickets_processed", 0),
                "unique_tickets": batch.get("tickets_unique", 0),
                "duplicates": batch.get("tickets_duplicated", 0),
                "eans_normalized": batch.get("eans_normalized", 0),
                "eans_valid": batch.get("eans_valid", 0),
                "products_matched": batch.get("products_matched", 0),
                "promotions_applied": batch.get("promotions_applied", 0),
                "status": batch.get("status", "unknown"),
                "started_at": batch.get("started_at"),
                "completed_at": batch.get("completed_at"),
                "run_id": batch.get("runId"),
            }

        except Exception as e:
            logger.error(f"❌ Error obteniendo estadísticas para {date}: {e}")
            return None

    def update_manual_correction(
        self, ticket_id: str, moderator_id: str, correction_type: str, correction_data: Dict
    ):
        """
        Guarda una corrección manual realizada por un moderador

        Args:
            ticket_id: ID del ticket corregido
            moderator_id: ID del moderador
            correction_type: Tipo de corrección ('product_match', 'ean_fix', 'duplicate_validation')
            correction_data: Datos de la corrección
        """
        timestamp = datetime.now().isoformat()

        try:
            # Guardar en moderation-results
            item = {
                "PK": f"TICKET#{ticket_id}",
                "SK": f"CORRECTION#{timestamp}",
                "ticketId": ticket_id,
                "correction_type": correction_type,
                "correction_data": correction_data,
                "corrected_by": moderator_id,
                "corrected_at": timestamp,
            }
            # Convertir floats a Decimal para DynamoDB
            item = dynamodb_cast(item)

            self.results_table.put_item(Item=item)

            # Guardar en audit log
            self.log_action(
                moderator_id=moderator_id,
                action=f"manual_correction_{correction_type}",
                entity_type="ticket",
                entity_id=ticket_id,
                details=correction_data,
            )

            logger.info(f"✅ Corrección manual guardada: {ticket_id} por {moderator_id}")

        except Exception as e:
            logger.error(f"❌ Error guardando corrección manual: {e}")
            raise
