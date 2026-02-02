"""
Repositorio para acceso a DynamoDB
"""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import List, Dict, Any, Optional
import boto3
from boto3.dynamodb.conditions import Key, Attr
import pandas as pd

from src.config.logger import logger
from src.config.settings import settings


class DynamoDBRepository:
    """Repositorio para leer y escribir en DynamoDB"""

    # Caché a nivel de clase para datos estáticos
    _brands_cache: Optional[pd.DataFrame] = None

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

        # Referencias a tablas
        self.bills_table = self.dynamodb.Table(settings.dynamodb_bills_table)
        self.items_table = self.dynamodb.Table(settings.dynamodb_items_table)
        self.promotions_table = self.dynamodb.Table(settings.dynamodb_promotions_table)
        self.brands_table = self.dynamodb.Table(settings.dynamodb_brands_table)
        self.headers_table = self.dynamodb.Table(settings.dynamodb_headers_table)

    def get_bills_by_date(self, date: str) -> pd.DataFrame:
        """
        Obtiene tickets del día especificado

        Args:
            date: Fecha en formato YYYY-MM-DD

        Returns:
            DataFrame con tickets (estructura aplanada, incluyendo datos del objeto 'bill')
        """
        logger.info(f"📥 Obteniendo tickets de DynamoDB para fecha: {date}")

        items: List[Dict[str, Any]] = []

        # 1) QUERY usando el índice (rápido y correcto)
        try:
            logger.info("⚡ Usando índice GSI_CreationDateOnly (QUERY)")

            response = self.bills_table.query(
                IndexName="GSI_CreationDateOnly",
                KeyConditionExpression=Key("creationDateOnly").eq(date),
            )
            items.extend(response.get("Items", []))

            while "LastEvaluatedKey" in response:
                response = self.bills_table.query(
                    IndexName="GSI_CreationDateOnly",
                    KeyConditionExpression=Key("creationDateOnly").eq(date),
                    ExclusiveStartKey=response["LastEvaluatedKey"],
                )
                items.extend(response.get("Items", []))

            logger.info(f"✅ Obtenidos {len(items)} tickets (por índice)")

        except Exception as e:
            logger.warning(
                "⚠️ No se pudo usar el índice GSI_CreationDateOnly. "
                f"Fallback a SCAN. Motivo: {e}"
            )

            # 2) Fallback SCAN (lento)
            try:
                response = self.bills_table.scan(FilterExpression=Attr("creationDateOnly").eq(date))
                items = response.get("Items", [])

                while "LastEvaluatedKey" in response:
                    response = self.bills_table.scan(
                        FilterExpression=Attr("creationDateOnly").eq(date),
                        ExclusiveStartKey=response["LastEvaluatedKey"],
                    )
                    items.extend(response.get("Items", []))

                logger.info(f"✅ Obtenidos {len(items)} tickets (por scan)")

            except Exception as e:
                logger.error(f"❌ Error obteniendo tickets: {e}")
                raise

        # Aplanar estructura: extraer campos del objeto 'bill' anidado
        flattened_items = self._flatten_bill_items(items)
        return pd.DataFrame(flattened_items)

    def _flatten_bill_items(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Aplana la estructura de items de bills extrayendo campos del objeto 'bill' anidado.

        La tabla bills-table tiene estructura:
        {
            id: string,
            bill: {
                textractMappedToVertexFormat: string,
                textractData: string,
                status: string,
                userId: string,
                ...
            },
            creationDateOnly: string,
            ...
        }

        Returns:
            Lista de items con estructura aplanada
        """
        flattened = []

        for item in items:
            flat_item = {
                # Campos de nivel superior
                "id": item.get("id"),
                "creationDateOnly": item.get("creationDateOnly"),
                "creationDate": item.get("creationDate"),
                "status": item.get("status"),
                "type": item.get("type"),
                "s3url": item.get("s3url") or item.get("S3url"),
                "GSI1PK": item.get("GSI1PK"),
                "GSI1SK": item.get("GSI1SK"),
                "GSI2PK": item.get("GSI2PK"),
                "GSI2SK": item.get("GSI2SK"),
            }

            # Extraer campos del objeto 'bill' anidado
            bill_obj = item.get("bill", {})
            if isinstance(bill_obj, dict):
                # Campos críticos para moderación
                flat_item["textractMappedToVertexFormat"] = bill_obj.get("textractMappedToVertexFormat")
                flat_item["textractData"] = bill_obj.get("textractData")

                # Otros campos útiles del bill
                flat_item["userId"] = bill_obj.get("userId")
                flat_item["hash"] = bill_obj.get("hash")
                flat_item["s3key"] = bill_obj.get("s3key")
                flat_item["changeHistory"] = bill_obj.get("changeHistory")

                # Si el status está en bill y no en nivel superior, usar ese
                if not flat_item["status"] and bill_obj.get("status"):
                    flat_item["status"] = bill_obj.get("status")

            flattened.append(flat_item)

        return flattened

    def get_items_by_bill_ids(self, bill_ids: List[str]) -> pd.DataFrame:
        """
        Obtiene items/productos de ticket-detected para una lista de bill_ids (UUID).

        Usa QUERY por PK billId con paralelismo (ThreadPoolExecutor).
        Incluye retry con backoff exponencial para manejar throttling.

        Args:
            bill_ids: Lista de UUIDs de bills

        Returns:
            DataFrame con items
        """
        if not bill_ids:
            logger.info("📥 No hay bill_ids para obtener items")
            return pd.DataFrame()

        max_workers = settings.dynamodb_max_workers
        logger.info(
            f"📥 Obteniendo items de DynamoDB para {len(bill_ids)} bills "
            f"(max_workers={max_workers})..."
        )

        all_items: List[Dict[str, Any]] = []
        processed_count = 0
        error_count = 0

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Enviar todas las queries en paralelo
            future_to_bill = {
                executor.submit(self._query_items_for_bill, bill_id): bill_id
                for bill_id in bill_ids
            }

            for future in as_completed(future_to_bill):
                bill_id = future_to_bill[future]
                processed_count += 1

                # Log de progreso cada 100 bills
                if processed_count % 100 == 0:
                    logger.info(f"   ... {processed_count}/{len(bill_ids)} bills procesados")

                try:
                    items = future.result()
                    all_items.extend(items)
                except Exception as e:
                    error_count += 1
                    logger.warning(f"⚠️ Error obteniendo items para bill {bill_id}: {e}")

        if error_count > 0:
            logger.warning(f"⚠️ {error_count} bills tuvieron errores")

        logger.info(f"✅ Obtenidos {len(all_items)} items total (por billId, paralelo)")
        return pd.DataFrame(all_items)

    def _query_items_for_bill(self, bill_id: str) -> List[Dict[str, Any]]:
        """
        Query items para un solo bill con retry y backoff exponencial.

        Args:
            bill_id: UUID del bill

        Returns:
            Lista de items
        """
        items: List[Dict[str, Any]] = []
        retry_attempts = settings.dynamodb_retry_attempts
        base_delay = settings.dynamodb_retry_base_delay

        for attempt in range(retry_attempts):
            try:
                resp = self.items_table.query(
                    KeyConditionExpression=Key("billId").eq(bill_id)
                )
                items.extend(resp.get("Items", []))

                # Manejar paginación
                while "LastEvaluatedKey" in resp:
                    resp = self.items_table.query(
                        KeyConditionExpression=Key("billId").eq(bill_id),
                        ExclusiveStartKey=resp["LastEvaluatedKey"],
                    )
                    items.extend(resp.get("Items", []))

                return items

            except Exception as e:
                # Si es throttling o error recuperable, hacer retry con backoff
                if attempt < retry_attempts - 1:
                    delay = base_delay * (2 ** attempt)  # Backoff exponencial
                    time.sleep(delay)
                else:
                    raise e

        return items

    def get_active_promotions(self, reference_date: Optional[str] = None) -> pd.DataFrame:
        """
        Obtiene promociones activas (donde reference_date está entre startDate y endDate).

        La tabla main-table-prod contiene promociones con:
        - PK = "promotion"
        - SK = promotion_id
        - GSI1PK = "promotion"
        - GSI1SK = endDate (fecha de fin)
        - data = { amount, brandID, name, description, startDate, endDate, type, ... }

        Args:
            reference_date: Fecha de referencia para filtrar (default: hoy).
                           Solo se retornan promociones donde startDate <= reference_date <= endDate.

        Returns:
            DataFrame con promociones activas (datos aplanados del Map 'data')
        """
        if reference_date is None:
            reference_date = datetime.now().strftime("%Y-%m-%d")

        logger.info(f"📥 Obteniendo promociones activas (fecha referencia: {reference_date})")

        items: List[Dict[str, Any]] = []

        # Query usando GSI1 con GSI1PK="promotion"
        # GSI1SK es el endDate, así que filtramos promociones que aún no expiraron
        try:
            logger.info("⚡ Usando índice GSI1 (QUERY por GSI1PK='promotion')")

            response = self.promotions_table.query(
                IndexName="GSI1",
                KeyConditionExpression=Key("GSI1PK").eq("promotion") & Key("GSI1SK").gte(reference_date),
            )
            items.extend(response.get("Items", []))

            while "LastEvaluatedKey" in response:
                response = self.promotions_table.query(
                    IndexName="GSI1",
                    KeyConditionExpression=Key("GSI1PK").eq("promotion") & Key("GSI1SK").gte(reference_date),
                    ExclusiveStartKey=response["LastEvaluatedKey"],
                )
                items.extend(response.get("Items", []))

            logger.info(f"✅ Obtenidos {len(items)} registros de promociones (por índice GSI1)")

        except Exception as e:
            logger.warning(f"⚠️ No se pudo usar índice GSI1. Fallback a SCAN. Motivo: {e}")

            # Fallback: SCAN con filtro por PK="promotion"
            try:
                response = self.promotions_table.scan(
                    FilterExpression=Attr("PK").eq("promotion")
                )
                items = response.get("Items", [])

                while "LastEvaluatedKey" in response:
                    response = self.promotions_table.scan(
                        FilterExpression=Attr("PK").eq("promotion"),
                        ExclusiveStartKey=response["LastEvaluatedKey"],
                    )
                    items.extend(response.get("Items", []))

                logger.info(f"✅ Obtenidos {len(items)} registros de promociones (por scan)")

            except Exception as e:
                logger.error(f"❌ Error obteniendo promociones: {e}")
                raise

        # Aplanar estructura: extraer datos del Map 'data' y filtrar por startDate
        flattened_items = self._flatten_promotion_items(items, reference_date)
        logger.info(f"✅ {len(flattened_items)} promociones activas después de filtrar por startDate")
        return pd.DataFrame(flattened_items)

    def _flatten_promotion_items(
        self, items: List[Dict[str, Any]], reference_date: str
    ) -> List[Dict[str, Any]]:
        """
        Aplana la estructura de promociones extrayendo campos del Map 'data'.

        También filtra por startDate <= reference_date (el filtro por endDate
        ya se hizo en la query).

        Args:
            items: Lista de items raw de DynamoDB
            reference_date: Fecha de referencia para filtrar por startDate

        Returns:
            Lista de promociones aplanadas y filtradas
        """
        flattened = []

        for item in items:
            data_map = item.get("data", {})
            if not isinstance(data_map, dict):
                continue

            # Verificar que startDate <= reference_date
            start_date = data_map.get("startDate", "")
            if start_date and start_date > reference_date:
                # Promoción aún no ha comenzado
                continue

            flat_item = {
                # Campos de nivel superior
                "promotion_id": item.get("SK"),
                "PK": item.get("PK"),
                "SK": item.get("SK"),
                "GSI1PK": item.get("GSI1PK"),
                "GSI1SK": item.get("GSI1SK"),
                # Campos del Map 'data'
                "amount": data_map.get("amount"),
                "brandID": data_map.get("brandID"),
                "name": data_map.get("name"),
                "description": data_map.get("description"),
                "startDate": data_map.get("startDate"),
                "endDate": data_map.get("endDate"),
                "type": data_map.get("type"),
                "supplierID": data_map.get("supplierID"),
                "listOfProducts": data_map.get("listOfProducts"),
            }

            flattened.append(flat_item)

        return flattened

    def get_all_brands(self, use_cache: bool = True) -> pd.DataFrame:
        """
        Obtiene todas las marcas/productos (con caché para evitar llamadas repetidas)

        La tabla main-table-prod contiene tanto usuarios como productos.
        Los productos tienen GSI1PK='brand' y sus datos están en un Map llamado 'data'.

        Args:
            use_cache: Si es True, usa caché si está disponible

        Returns:
            DataFrame con productos (datos extraídos del Map 'data')
        """
        # Usar caché si está disponible y habilitado
        if use_cache and DynamoDBRepository._brands_cache is not None:
            logger.info(f"📦 Usando caché de marcas ({len(DynamoDBRepository._brands_cache)} marcas)")
            return DynamoDBRepository._brands_cache

        logger.info("📥 Obteniendo marcas de DynamoDB (GSI1PK='brand')...")

        items: List[Dict[str, Any]] = []

        # Usar QUERY con GSI1 para filtrar solo productos (GSI1PK='brand')
        try:
            logger.info("⚡ Usando índice GSI1 (QUERY por GSI1PK='brand')")

            response = self.brands_table.query(
                IndexName="GSI1",
                KeyConditionExpression=Key("GSI1PK").eq("brand"),
            )
            items.extend(response.get("Items", []))

            while "LastEvaluatedKey" in response:
                response = self.brands_table.query(
                    IndexName="GSI1",
                    KeyConditionExpression=Key("GSI1PK").eq("brand"),
                    ExclusiveStartKey=response["LastEvaluatedKey"],
                )
                items.extend(response.get("Items", []))

            logger.info(f"✅ Obtenidos {len(items)} productos (por índice GSI1)")

        except Exception as e:
            logger.warning(f"⚠️ No se pudo usar índice GSI1. Fallback a SCAN con filtro. Motivo: {e}")

            # Fallback: SCAN con filtro por GSI1PK='brand'
            response = self.brands_table.scan(
                FilterExpression=Attr("GSI1PK").eq("brand")
            )
            items = response.get("Items", [])

            while "LastEvaluatedKey" in response:
                response = self.brands_table.scan(
                    FilterExpression=Attr("GSI1PK").eq("brand"),
                    ExclusiveStartKey=response["LastEvaluatedKey"],
                )
                items.extend(response.get("Items", []))

            logger.info(f"✅ Obtenidos {len(items)} productos (por scan con filtro)")

        # Extraer datos del Map 'data' y aplanar la estructura
        flattened_items = []
        for item in items:
            flat_item = {
                "PK": item.get("PK"),
                "SK": item.get("SK"),
                "GSI1PK": item.get("GSI1PK"),
                "GSI1SK": item.get("GSI1SK"),  # Este es el brand UUID
            }

            # Extraer campos del Map 'data' si existe
            data_map = item.get("data", {})
            if isinstance(data_map, dict):
                flat_item["name"] = data_map.get("name")
                flat_item["description"] = data_map.get("description")
                flat_item["category"] = data_map.get("category")
                flat_item["measure"] = data_map.get("measure")
                flat_item["weight"] = data_map.get("weight")
                flat_item["imageUrl"] = data_map.get("imageUrl")
                flat_item["supplierId"] = data_map.get("supplierId")
                flat_item["active"] = data_map.get("active")

            flattened_items.append(flat_item)

        df = pd.DataFrame(flattened_items)
        DynamoDBRepository._brands_cache = df
        logger.info(f"✅ Obtenidas {len(df)} marcas (cacheadas)")
        return df

    def update_ticket_status(
        self,
        ticket_id: str,
        status: str,
        reason: Optional[str] = None,
        duplicate_of: Optional[str] = None,
    ) -> bool:
        """
        Actualiza el estado de un ticket

        Args:
            ticket_id: ID del ticket
            status: Nuevo estado
            reason: Razón del cambio
            duplicate_of: ID del ticket original si es duplicado

        Returns:
            True si se actualizó correctamente
        """
        try:
            update_expr = "SET #status = :status, updatedAt = :updated_at"
            expr_names = {"#status": "status"}
            expr_values = {":status": status, ":updated_at": datetime.utcnow().isoformat()}

            if reason:
                update_expr += ", moderationReason = :reason"
                expr_values[":reason"] = reason

            if duplicate_of:
                update_expr += ", duplicateOf = :duplicate_of"
                expr_values[":duplicate_of"] = duplicate_of

            self.bills_table.update_item(
                Key={"PK": f"BILL#{ticket_id}", "SK": "METADATA"},
                UpdateExpression=update_expr,
                ExpressionAttributeNames=expr_names,
                ExpressionAttributeValues=expr_values,
            )

            return True

        except Exception as e:
            logger.error(f"❌ Error actualizando ticket {ticket_id}: {e}")
            return False

    def batch_update_ticket_statuses(self, updates: List[Dict[str, Any]]) -> int:
        """
        Actualiza múltiples tickets en batch

        Args:
            updates: Lista de dicts con {ticket_id, status, reason, duplicate_of}

        Returns:
            Número de tickets actualizados
        """
        logger.info(f"📝 Actualizando {len(updates)} tickets en DynamoDB...")

        success_count = 0
        for update in updates:
            if self.update_ticket_status(**update):
                success_count += 1

        logger.info(f"✅ Actualizados {success_count}/{len(updates)} tickets")
        return success_count
