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
                    user_id = str(row.get('userId', 'unknown'))
                    item = {
                        "PK": f"TICKET#{row['ticketId']}",
                        "SK": sk_value,
                        "GSI1PK": f"USER#{user_id}",
                        "GSI1SK": f"DATE#{date_str}",
                        # GSI2 para queries eficientes por fecha
                        "GSI2PK": f"DATE#{date_str}",
                        "GSI2SK": sk_value,
                        # GSI3 para queries por usuario sin filtro de fecha
                        "GSI3PK": f"USER#{user_id}",
                        "GSI3SK": f"{timestamp}#{row['ticketId']}",
                        # Información del ticket
                        "ticketId": str(row["ticketId"]),
                        "userId": user_id,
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
                    user_id = str(row.get("userId", "unknown"))
                    sk_value = f"EAN#{timestamp}#{row.get('ean_original', 'unknown')}"
                    item = {
                        "PK": f"TICKET#{row['ticketId']}",
                        "SK": sk_value,
                        "GSI1PK": f"DATE#{date_str}",
                        "GSI1SK": f"EAN_VALID#{row.get('ean_valido', False)}",
                        # GSI2 para queries eficientes por fecha
                        "GSI2PK": f"DATE#{date_str}",
                        "GSI2SK": sk_value,
                        # GSI3 para queries por usuario
                        "GSI3PK": f"USER#{user_id}",
                        "GSI3SK": f"{timestamp}#{row['ticketId']}",
                        # Información del ticket
                        "ticketId": str(row["ticketId"]),
                        "userId": user_id,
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
        Actualiza un registro existente con una corrección manual del moderador

        Args:
            ticket_id: ID del ticket corregido
            moderator_id: ID del moderador
            correction_type: Tipo de corrección ('product_match', 'ean_fix', 'duplicate_validation')
            correction_data: Datos de la corrección
        """
        timestamp = datetime.now().isoformat()

        try:
            # Primero obtener el registro RESULT más reciente para este ticket
            response = self.results_table.query(
                KeyConditionExpression="PK = :pk AND begins_with(SK, :sk_prefix)",
                ExpressionAttributeValues={
                    ":pk": f"TICKET#{ticket_id}",
                    ":sk_prefix": "RESULT#"
                },
                ScanIndexForward=False,  # Más reciente primero
                Limit=1
            )

            items = response.get("Items", [])

            if not items:
                logger.warning(f"No se encontró registro RESULT para ticket {ticket_id}, creando nuevo")
                # Si no existe, crear uno nuevo
                item = {
                    "PK": f"TICKET#{ticket_id}",
                    "SK": f"RESULT#{timestamp}",
                    "ticketId": ticket_id,
                    "corrected_by": moderator_id,
                    "corrected_at": timestamp,
                }
            else:
                # Actualizar el registro existente
                existing_item = items[0]
                pk = existing_item["PK"]
                sk = existing_item["SK"]

                # Capturar estado anterior para audit log
                previous_state = {}
                new_state = {}

                # Construir la expresión de actualización
                update_expr_parts = []
                expr_attr_values = {}

                # Agregar campos según el tipo de corrección
                if correction_type == "product_match":
                    # Capturar estado anterior
                    previous_state = {
                        "product_matched_id": existing_item.get("product_matched_id"),
                        "product_matched_name": existing_item.get("product_matched_name"),
                        "match_method": existing_item.get("match_method"),
                        "match_confidence": existing_item.get("match_confidence")
                    }
                    # Estado nuevo
                    new_state = {
                        "product_matched_id": correction_data.get("product_id"),
                        "product_matched_name": correction_data.get("product_name"),
                        "match_method": "manual_assignment",
                        "match_confidence": correction_data.get("confidence", 100)
                    }

                    update_expr_parts.extend([
                        "product_matched_id = :product_id",
                        "product_matched_name = :product_name",
                        "match_method = :method",
                        "match_confidence = :confidence"
                    ])
                    expr_attr_values.update({
                        ":product_id": correction_data.get("product_id"),
                        ":product_name": correction_data.get("product_name"),
                        ":method": "manual_assignment",
                        ":confidence": Decimal(str(correction_data.get("confidence", 100)))
                    })

                elif correction_type == "ean_fix":
                    # Capturar estado anterior
                    previous_state = {
                        "ean_normalized": existing_item.get("ean_normalized")
                    }
                    new_state = {
                        "ean_normalized": correction_data.get("ean_corrected")
                    }

                    update_expr_parts.append("ean_normalized = :ean_corrected")
                    expr_attr_values[":ean_corrected"] = correction_data.get("ean_corrected")

                elif correction_type == "duplicate_validation":
                    action = correction_data.get("action")

                    # Capturar estado anterior
                    previous_state = {
                        "status": existing_item.get("status"),
                        "duplicate_of": existing_item.get("duplicate_of"),
                        "duplicate_validated": existing_item.get("duplicate_validated")
                    }

                    if action == "confirm":
                        new_state = {"duplicate_validated": True}
                        update_expr_parts.append("duplicate_validated = :validated")
                        expr_attr_values[":validated"] = True
                    else:  # reject
                        new_state = {"status": "approved", "duplicate_of": None}
                        update_expr_parts.extend([
                            "status = :status",
                            "duplicate_of = :dup_of"
                        ])
                        expr_attr_values.update({
                            ":status": "approved",
                            ":dup_of": None
                        })

                # Agregar campos comunes de corrección
                update_expr_parts.extend([
                    "corrected_by = :moderator",
                    "corrected_at = :timestamp"
                ])
                expr_attr_values.update({
                    ":moderator": moderator_id,
                    ":timestamp": timestamp
                })

                # Ejecutar UPDATE
                update_expression = "SET " + ", ".join(update_expr_parts)

                self.results_table.update_item(
                    Key={"PK": pk, "SK": sk},
                    UpdateExpression=update_expression,
                    ExpressionAttributeValues=expr_attr_values
                )

            # Guardar en audit log con estado anterior y nuevo
            audit_details = {
                **correction_data,
                "previous_state": previous_state if previous_state else None,
                "new_state": new_state if new_state else None
            }

            self.log_action(
                moderator_id=moderator_id,
                action=f"manual_correction_{correction_type}",
                entity_type="ticket",
                entity_id=ticket_id,
                previous_status=str(previous_state) if previous_state else None,
                new_status=str(new_state) if new_state else None,
                details=audit_details,
            )

            logger.info(f"✅ Corrección manual actualizada: {ticket_id} por {moderator_id}")

        except Exception as e:
            logger.error(f"❌ Error guardando corrección manual: {e}")
            raise

    def get_user_tickets(
        self,
        user_id: str,
        limit: int = 100,
        last_evaluated_key: Optional[Dict] = None
    ) -> Dict[str, any]:
        """
        Obtiene todos los tickets de un usuario usando GSI3

        Args:
            user_id: ID del usuario
            limit: Número máximo de resultados (default: 100)
            last_evaluated_key: Clave para paginación

        Returns:
            Dict con:
            - items: Lista de tickets del usuario
            - last_evaluated_key: Clave para siguiente página (si hay más)
            - count: Número de items retornados
        """
        try:
            query_params = {
                "IndexName": "GSI3",
                "KeyConditionExpression": "GSI3PK = :user",
                "ExpressionAttributeValues": {":user": f"USER#{user_id}"},
                "Limit": limit,
                "ScanIndexForward": False,  # Más recientes primero
            }

            if last_evaluated_key:
                query_params["ExclusiveStartKey"] = last_evaluated_key

            response = self.results_table.query(**query_params)

            items = response.get("Items", [])

            logger.info(f"📊 Obtenidos {len(items)} tickets para usuario {user_id}")

            return {
                "items": items,
                "last_evaluated_key": response.get("LastEvaluatedKey"),
                "count": len(items)
            }

        except Exception as e:
            logger.error(f"❌ Error obteniendo tickets para usuario {user_id}: {e}")
            return {"items": [], "last_evaluated_key": None, "count": 0}

    def get_user_stats(self, user_id: str) -> Optional[Dict]:
        """
        Obtiene estadísticas agregadas de un usuario

        Args:
            user_id: ID del usuario

        Returns:
            Dict con estadísticas:
            - total_tickets: Total de tickets del usuario
            - approved: Tickets aprobados
            - duplicated: Tickets duplicados
            - no_match: Tickets sin match
            - avg_confidence: Confianza promedio de matching
        """
        try:
            # Obtener todos los tickets del usuario (en bloques si es necesario)
            all_tickets = []
            last_key = None

            # Limitar a 1000 tickets para evitar timeouts
            max_iterations = 10
            iteration = 0

            while iteration < max_iterations:
                result = self.get_user_tickets(
                    user_id=user_id,
                    limit=100,
                    last_evaluated_key=last_key
                )

                all_tickets.extend(result["items"])
                last_key = result.get("last_evaluated_key")

                if not last_key:
                    break

                iteration += 1

            # Calcular estadísticas
            total = len(all_tickets)

            if total == 0:
                return None

            approved = sum(1 for t in all_tickets if t.get("status") == "aprobado")
            duplicated = sum(1 for t in all_tickets if t.get("status") == "duplicado")
            no_match = sum(1 for t in all_tickets
                          if not t.get("product_matched_id") or t.get("product_matched_id") == "NOT_FOUND")

            # Calcular confianza promedio (solo de los que tienen match)
            confidences = [
                float(t.get("match_confidence", 0))
                for t in all_tickets
                if t.get("match_confidence")
            ]
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0

            stats = {
                "user_id": user_id,
                "total_tickets": total,
                "approved": approved,
                "duplicated": duplicated,
                "no_match": no_match,
                "with_match": total - no_match,
                "avg_confidence": round(avg_confidence, 2),
                "duplicate_rate": round((duplicated / total) * 100, 2) if total > 0 else 0,
                "match_rate": round(((total - no_match) / total) * 100, 2) if total > 0 else 0,
            }

            logger.info(f"📊 Estadísticas calculadas para usuario {user_id}: {stats}")
            return stats

        except Exception as e:
            logger.error(f"❌ Error calculando estadísticas para usuario {user_id}: {e}")
            return None

    def approve_tickets_batch(
        self,
        tickets: List[Dict],
        moderator_id: str = "moderator"
    ) -> Dict[str, int]:
        """
        Aprueba tickets en batch actualizando la tabla bills-table.

        Esta es la acción final que permite a los usuarios recibir cashback.

        Args:
            tickets: Lista de dicts con estructura:
                - ticket_id: ID del ticket (UUID)
                - status: 'approved' o 'duplicated'
                - duplicate_of: (opcional) ID del ticket original si es duplicado
            moderator_id: ID del moderador que aprueba

        Returns:
            Dict con estadísticas: {approved, duplicated, errors}
        """
        timestamp = datetime.now().isoformat()

        # Acceder a bills-table a través de DynamoDB
        bills_table = self.dynamodb.Table(settings.dynamodb_bills_table)

        stats = {
            "approved": 0,
            "duplicated": 0,
            "errors": 0,
            "total": len(tickets)
        }

        logger.info(f"📝 Aprobando {len(tickets)} tickets en bills-table...")

        for ticket in tickets:
            ticket_id = ticket.get("ticket_id")
            status = ticket.get("status", "approved")
            duplicate_of = ticket.get("duplicate_of")

            try:
                # Construir expresión de actualización
                # La tabla bills-table usa 'id' como clave primaria
                update_expr = "SET #status = :status, moderatedAt = :mod_at, moderatedBy = :mod_by"
                expr_names = {"#status": "status"}
                expr_values = {
                    ":status": status,
                    ":mod_at": timestamp,
                    ":mod_by": moderator_id
                }

                if status == "duplicated" and duplicate_of:
                    update_expr += ", duplicateOf = :dup_of"
                    expr_values[":dup_of"] = duplicate_of

                bills_table.update_item(
                    Key={"id": ticket_id},
                    UpdateExpression=update_expr,
                    ExpressionAttributeNames=expr_names,
                    ExpressionAttributeValues=expr_values
                )

                if status == "approved":
                    stats["approved"] += 1
                else:
                    stats["duplicated"] += 1

                # Log audit
                self.log_action(
                    moderator_id=moderator_id,
                    action="approve_batch",
                    entity_type="ticket",
                    entity_id=ticket_id,
                    new_status=status,
                    details={
                        "duplicate_of": duplicate_of,
                        "batch_approval": True
                    }
                )

            except Exception as e:
                logger.error(f"❌ Error aprobando ticket {ticket_id}: {e}")
                stats["errors"] += 1

        logger.info(
            f"✅ Batch approval completado: "
            f"{stats['approved']} aprobados, "
            f"{stats['duplicated']} duplicados, "
            f"{stats['errors']} errores"
        )

        return stats

    def get_tickets_pending_approval(self, date: str) -> List[Dict]:
        """
        Obtiene tickets pendientes de aprobación para una fecha.

        Lee de moderation-results los tickets procesados que aún no han sido
        aprobados en bills-table.

        Args:
            date: Fecha en formato YYYY-MM-DD

        Returns:
            Lista de tickets con su información de moderación
        """
        try:
            # Obtener todos los resultados de moderación para la fecha
            response = self.results_table.query(
                IndexName="GSI2",
                KeyConditionExpression="GSI2PK = :date AND begins_with(GSI2SK, :prefix)",
                ExpressionAttributeValues={
                    ":date": f"DATE#{date}",
                    ":prefix": "RESULT#"
                }
            )

            items = response.get("Items", [])

            # Paginar si hay más resultados
            while "LastEvaluatedKey" in response:
                response = self.results_table.query(
                    IndexName="GSI2",
                    KeyConditionExpression="GSI2PK = :date AND begins_with(GSI2SK, :prefix)",
                    ExpressionAttributeValues={
                        ":date": f"DATE#{date}",
                        ":prefix": "RESULT#"
                    },
                    ExclusiveStartKey=response["LastEvaluatedKey"]
                )
                items.extend(response.get("Items", []))

            # Transformar a formato legible
            tickets = []
            for item in items:
                status = item.get("status", "unknown")

                # Determinar el estado final para aprobación
                if status == "duplicado":
                    final_status = "duplicated"
                elif status in ["aprobado", "approved"]:
                    final_status = "approved"
                else:
                    final_status = "approved"  # Por defecto aprobar

                tickets.append({
                    "ticket_id": item.get("ticketId"),
                    "user_id": item.get("userId"),
                    "date": item.get("date"),
                    "moderation_status": status,
                    "final_status": final_status,
                    "duplicate_of": item.get("duplicate_of"),
                    "similarity_score": float(item.get("similarity_score", 0)),
                    "match_confidence": float(item.get("match_confidence", 0)),
                    "corrected_by": item.get("corrected_by"),
                    "processed_at": item.get("processed_at")
                })

            logger.info(f"📊 Encontrados {len(tickets)} tickets para aprobar en {date}")
            return tickets

        except Exception as e:
            logger.error(f"❌ Error obteniendo tickets pendientes: {e}")
            return []
