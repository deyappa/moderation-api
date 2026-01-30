"""
Pipeline completo de moderación
Orquesta todos los servicios
"""
from datetime import datetime, timedelta
from typing import Optional, Dict

import pandas as pd

from src.config.logger import logger
from src.config.settings import settings
from src.repositories.dynamodb_repository import DynamoDBRepository
from src.repositories.moderation_dynamodb_repository import ModerationDynamoDBRepository
from src.services.duplicate_detection import DuplicateDetectionService
from src.services.ean_normalization import EANNormalizationService
from src.services.product_matching import ProductMatchingService
from src.services.product_matching_advanced import ProductMatchingAdvancedService
from src.services.buenos_dias_service import BuenosDiasService
from src.services.embedding_service import EmbeddingService
from src.services.promotion_service import PromotionService
from src.services.report_generator import ReportGeneratorService


class ModerationPipeline:
    """Pipeline completo de moderación"""

    def __init__(self):
        """Inicializa el pipeline de moderación."""
        # Repositorios
        self.dynamodb_repo = DynamoDBRepository()
        self.moderation_repo = ModerationDynamoDBRepository()

        # Servicios básicos
        self.duplicate_service = DuplicateDetectionService()
        self.ean_service = EANNormalizationService()
        self.matching_service = ProductMatchingService()
        self.promotion_service = PromotionService()
        self.report_service = ReportGeneratorService()

        # Servicios avanzados
        self.embedding_service = EmbeddingService()
        self.advanced_matching_service = ProductMatchingAdvancedService(self.embedding_service)
        self.buenos_dias_service = BuenosDiasService(self.embedding_service)

    def run(
        self,
        date: Optional[str] = None,
        skip_duplicates: bool = False,
        skip_eans: bool = False,
        use_advanced_matching: bool = True,
        dry_run: bool = False,
        safe_mode: bool = False,
    ) -> Dict:
        """
        Ejecuta el pipeline completo

        Args:
            date: Fecha a procesar (YYYY-MM-DD), por defecto ayer
            skip_duplicates: Omitir detección de duplicados
            skip_eans: Omitir normalización de EANs
            use_advanced_matching: Usar matching avanzado con embeddings
            dry_run: Si True, NO escribe en DynamoDB ni S3 (solo procesa y muestra)
            safe_mode: Si True, guarda en moderation-* pero NO modifica bills

        Returns:
            Dict con estadísticas del procesamiento
        """
        # Determinar fecha
        if date is None:
            process_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        else:
            process_date = date

        logger.info(f"\n{'='*60}")
        logger.info(f"🚀 INICIANDO PIPELINE DE MODERACIÓN - {process_date}")
        if dry_run:
            logger.info(f"🔒 MODO DRY-RUN: Sin escritura en DynamoDB ni S3")
        elif safe_mode:
            logger.info(f"🛡️ MODO SAFE: NO se modificará la tabla bills")
        logger.info(f"{'='*60}\n")

        stats = {
            "date": process_date,
            "started_at": datetime.now().isoformat(),
            "dry_run": dry_run,
            "safe_mode": safe_mode,
        }

        try:
            # Pre-cargar modelo de embeddings si se usa matching avanzado
            if use_advanced_matching:
                logger.info("🧠 Pre-cargando modelo de embeddings...")
                self.advanced_matching_service.preload_model()

            # ========================================
            # PASO 1: CARGAR DATOS DE DYNAMODB
            # ========================================
            logger.info("\n[1/8] 📥 Cargando datos desde DynamoDB...")

            tickets_df = self.dynamodb_repo.get_bills_by_date(process_date)

            # Obtener bill_ids del DataFrame de tickets para hacer QUERY por billId
            # En bills-table-prod el "id" es el UUID del bill
            bill_ids = tickets_df.get("id", pd.Series(dtype=str)).dropna().astype(str).unique().tolist()

            # Traer items desde ticket-detected-prod-prod haciendo QUERY por billId (NO scan por fecha)
            items_df = self.dynamodb_repo.get_items_by_bill_ids(bill_ids)
            promotions_df = self.dynamodb_repo.get_active_promotions()
            brands_df = self.dynamodb_repo.get_all_brands()

            stats["tickets_loaded"] = len(tickets_df)
            stats["items_loaded"] = len(items_df)

            logger.info(f"   ✅ Cargados {len(tickets_df)} tickets, {len(items_df)} items")

            # ========================================
            # PASO 2: DETECTAR DUPLICADOS
            # ========================================
            if not skip_duplicates and not tickets_df.empty:
                logger.info("\n[2/8] 🔍 Detectando duplicados...")

                duplicates_df = self.duplicate_service.process_tickets(tickets_df)

                # Verificar si el DataFrame tiene resultados y la columna 'estado'
                if duplicates_df.empty or "estado" not in duplicates_df.columns:
                    logger.warning("   ⚠️ No se pudieron procesar duplicados (DataFrame vacío)")
                    duplicated = pd.DataFrame()
                    unique_tickets = pd.DataFrame()
                    stats["tickets_duplicated"] = 0
                    stats["tickets_unique"] = len(tickets_df)
                    stats["tickets_sin_verificar"] = 0
                else:
                    # Filtrar por estado
                    duplicated = duplicates_df[duplicates_df["estado"] == "duplicado"]
                    unique_tickets = duplicates_df[duplicates_df["estado"] == "único"]
                    sin_verificar = duplicates_df[duplicates_df["estado"] == "sin_verificar"]

                    stats["tickets_duplicated"] = len(duplicated)
                    stats["tickets_unique"] = len(unique_tickets)
                    stats["tickets_sin_verificar"] = len(sin_verificar)

                    if len(duplicated) > 0:
                        logger.info(
                            f"   ✅ Detectados {len(duplicated)} duplicados ({len(duplicated)/len(tickets_df)*100:.1f}%)"
                        )
                    if len(unique_tickets) > 0:
                        logger.info(f"   ✅ {len(unique_tickets)} tickets únicos verificados")
                    if len(sin_verificar) > 0:
                        logger.info(f"   ⚠️ {len(sin_verificar)} tickets sin verificar (sin datos textract)")

                # Guardar resultados en DynamoDB moderation-results (solo si hay datos)
                if not dry_run and not duplicates_df.empty:
                    self.moderation_repo.save_moderation_results(duplicates_df)
                elif dry_run and not duplicates_df.empty:
                    logger.info(f"   🔒 DRY-RUN: NO se guardaron resultados en moderation-results")

                # Actualizar DynamoDB bills (SOLO si NO es dry_run NI safe_mode)
                if not duplicated.empty and len(duplicated) > 0:
                    if dry_run:
                        logger.info(
                            f"   🔒 DRY-RUN: NO se actualizó la tabla bills ({len(duplicated)} tickets)"
                        )
                    elif safe_mode:
                        logger.info(
                            f"   🛡️ SAFE MODE: NO se actualizó la tabla bills ({len(duplicated)} tickets)"
                        )
                    else:
                        updates = []
                        for _, dup in duplicated.iterrows():
                            updates.append(
                                {
                                    "ticket_id": dup["ticketId"],
                                    "status": "DUPLICATE",
                                    "reason": dup["motivo"],
                                    "duplicate_of": dup["duplicadoDe"]
                                    if dup["duplicadoDe"] != "-"
                                    else None,
                                }
                            )

                        self.dynamodb_repo.batch_update_ticket_statuses(updates)
                        logger.info(
                            f"   ✅ Actualizada tabla bills ({len(duplicated)} tickets marcados como duplicados)"
                        )
            else:
                logger.info("\n[2/8] ⏭️  Omitiendo detección de duplicados")
                duplicates_df = pd.DataFrame()
                stats["tickets_duplicated"] = 0

            # ========================================
            # PASO 3: NORMALIZAR EANS
            # ========================================
            # Detectar si items_df ya tiene el campo 'ean' (nueva estructura de DynamoDB)
            items_have_ean = "ean" in items_df.columns and items_df["ean"].notna().any()

            if not skip_eans and not tickets_df.empty:
                logger.info("\n[3/8] 🏷️  Normalizando EANs...")

                if items_have_ean:
                    # NUEVO FLUJO: items_df ya tiene EAN, normalizar in-place
                    logger.info("   📦 Usando EANs directamente de items_df (nueva estructura)")
                    items_df = self.ean_service.normalize_eans_in_items_df(items_df)

                    stats["eans_normalized"] = len(items_df)
                    stats["eans_valid"] = int(items_df["ean_valido"].sum())
                    eans_df = pd.DataFrame()  # No se usa en el nuevo flujo
                else:
                    # FLUJO ANTIGUO: extraer EANs del textract (fallback para items viejos)
                    logger.info("   📜 Extrayendo EANs del textract (estructura antigua)")
                    eans_df = self.ean_service.process_eans_from_tickets(tickets_df)

                    stats["eans_normalized"] = len(eans_df)
                    stats["eans_valid"] = (
                        int(eans_df["ean_valido"].sum())
                        if not eans_df.empty and "ean_valido" in eans_df.columns
                        else 0
                    )

                logger.info(
                    f"   ✅ Normalizados {stats['eans_normalized']} EANs ({stats['eans_valid']} válidos)"
                )

                # Guardar en DynamoDB moderation-results (solo en flujo antiguo)
                if not dry_run and not eans_df.empty:
                    self.moderation_repo.save_ean_results(eans_df)
                elif dry_run and not eans_df.empty:
                    logger.info(f"   🔒 DRY-RUN: NO se guardaron EANs en moderation-results")
            else:
                logger.info("\n[3/8] ⏭️  Omitiendo normalización de EANs")
                eans_df = pd.DataFrame()
                stats["eans_normalized"] = 0
                stats["eans_valid"] = 0

            # ========================================
            # PASO 4: MATCHING DE PRODUCTOS
            # ========================================
            logger.info("\n[4/8] 🔗 Matching de productos...")

            matched_df = pd.DataFrame()

            if use_advanced_matching:
                # Cargar catálogo con embeddings desde S3
                logger.info("   📚 Cargando catálogo desde S3...")
                catalog_embeddings = self.embedding_service.get_catalog_embeddings()

                if catalog_embeddings is not None and not catalog_embeddings.empty:
                    logger.info(f"   ✅ Catálogo cargado: {len(catalog_embeddings)} productos")

                    # Separar tickets de Buenos Días de otros
                    if "cuit" in tickets_df.columns:
                        buenos_dias_tickets = tickets_df[
                            tickets_df["cuit"] == settings.buenos_dias_cuit
                        ]
                        other_tickets = tickets_df[
                            tickets_df["cuit"] != settings.buenos_dias_cuit
                        ]
                    else:
                        # Si no hay columna cuit, todos van a matching general
                        buenos_dias_tickets = pd.DataFrame()
                        other_tickets = tickets_df

                    # Inicializar variables para tracking de stats
                    bd_matched = pd.DataFrame()
                    general_matched = pd.DataFrame()

                    # Matching Buenos Días (catálogo específico)
                    if not buenos_dias_tickets.empty:
                        logger.info(
                            f"   🏪 Matching Buenos Días: {len(buenos_dias_tickets)} tickets"
                        )
                        # Usar "id" (UUID del bill) para el join, NO "ticketId"
                        bd_items = items_df[
                            items_df["billId"].isin(buenos_dias_tickets["id"].astype(str))
                        ]

                        if not bd_items.empty:
                            if items_have_ean:
                                # NUEVO FLUJO: items_df ya tiene EAN normalizado, usar directamente
                                bd_items_with_ean = bd_items.copy()
                                # Renombrar ean_normalized a ean para compatibilidad
                                if "ean_normalized" in bd_items_with_ean.columns:
                                    bd_items_with_ean["ean"] = bd_items_with_ean["ean_normalized"]
                            elif not eans_df.empty:
                                # FLUJO ANTIGUO: Merge items con EANs normalizados
                                ean_cols = ["ticketId", "ean", "cantidad", "ean_valido"]
                                available_ean_cols = [c for c in ean_cols if c in eans_df.columns]

                                bd_items_with_ean = bd_items.merge(
                                    eans_df[available_ean_cols],
                                    left_on="billId",
                                    right_on="ticketId",
                                    how="left",
                                )
                            else:
                                bd_items_with_ean = bd_items.copy()

                            bd_matched = self.buenos_dias_service.match_products_batch(
                                bd_items_with_ean
                            )
                            if not bd_matched.empty:
                                matched_df = pd.concat([matched_df, bd_matched], ignore_index=True)

                    # Matching general con embeddings para otros tickets
                    if not other_tickets.empty:
                        logger.info(f"   🔗 Matching general: {len(other_tickets)} tickets")
                        # Usar "id" (UUID del bill) para el join, NO "ticketId"
                        other_items = items_df[items_df["billId"].isin(other_tickets["id"].astype(str))]

                        if not other_items.empty:
                            if items_have_ean:
                                # NUEVO FLUJO: items_df ya tiene EAN normalizado, usar directamente
                                other_items_with_ean = other_items.copy()
                                # Renombrar ean_normalized a ean para compatibilidad
                                if "ean_normalized" in other_items_with_ean.columns:
                                    other_items_with_ean["ean"] = other_items_with_ean["ean_normalized"]
                            elif not eans_df.empty:
                                # FLUJO ANTIGUO: Merge items con EANs normalizados
                                ean_cols = ["ticketId", "ean", "cantidad", "ean_valido"]
                                available_ean_cols = [c for c in ean_cols if c in eans_df.columns]

                                other_items_with_ean = other_items.merge(
                                    eans_df[available_ean_cols],
                                    left_on="billId",
                                    right_on="ticketId",
                                    how="left",
                                )
                            else:
                                other_items_with_ean = other_items.copy()

                            general_matched = self.advanced_matching_service.match_products_batch(
                                other_items_with_ean, catalog_embeddings
                            )
                            if not general_matched.empty:
                                matched_df = pd.concat(
                                    [matched_df, general_matched], ignore_index=True
                                )

                    if not matched_df.empty and "matched" in matched_df.columns:
                        stats["products_matched"] = int(matched_df["matched"].sum())
                        stats["products_matched_buenos_dias"] = (
                            int(bd_matched["matched"].sum())
                            if not bd_matched.empty and "matched" in bd_matched.columns
                            else 0
                        )
                        stats["products_matched_general"] = (
                            stats["products_matched"] - stats["products_matched_buenos_dias"]
                        )
                        logger.info(f"   ✅ Matched {stats['products_matched']} productos")
                        logger.info(f"      - Buenos Días: {stats['products_matched_buenos_dias']}")
                        logger.info(f"      - General: {stats['products_matched_general']}")
                    else:
                        stats["products_matched"] = 0
                        logger.info("   ⚠️  No se pudo hacer matching")
                else:
                    logger.warning(
                        "   ⚠️  No se pudo cargar catálogo desde S3, usando matching básico"
                    )
                    use_advanced_matching = False

            # Fallback a matching básico si no se usa avanzado
            if not use_advanced_matching:
                catalog_df = brands_df

                if not eans_df.empty and not catalog_df.empty:
                    matched_df = self.matching_service.match_products(
                        tickets_df, eans_df, catalog_df
                    )

                    if not matched_df.empty and "match_confidence" in matched_df.columns:
                        stats["products_matched"] = len(
                            matched_df[matched_df["match_confidence"] >= 50]
                        )
                    else:
                        stats["products_matched"] = 0

                    logger.info(
                        f"   ✅ Matched {stats['products_matched']} productos (método básico)"
                    )
                else:
                    logger.info("   ⚠️  Sin datos para matching")
                    stats["products_matched"] = 0

            # ========================================
            # PASO 5: APLICAR PROMOCIONES
            # ========================================
            logger.info("\n[5/8] 🎁 Aplicando promociones...")

            if not matched_df.empty and not promotions_df.empty:
                promoted_df = self.promotion_service.apply_promotions(matched_df, promotions_df)

                with_promo = promoted_df[promoted_df["promotion_id"].notna()]
                stats["promotions_applied"] = len(with_promo)
                stats["total_promotion_amount"] = (
                    with_promo["promotion_amount"].sum() if len(with_promo) > 0 else 0
                )

                logger.info(
                    f"   ✅ Aplicadas {stats['promotions_applied']} promociones (${stats['total_promotion_amount']:,.2f})"
                )
            else:
                logger.info("   ⚠️  Sin datos para promociones")
                promoted_df = matched_df.copy() if not matched_df.empty else pd.DataFrame()
                stats["promotions_applied"] = 0
                stats["total_promotion_amount"] = 0

            # ========================================
            # PASO 6: APLICAR LÍMITES DE NEGOCIO
            # ========================================
            logger.info("\n[6/8] 🚦 Aplicando límites de negocio...")

            if not promoted_df.empty:
                final_df = self.promotion_service.apply_business_limits(promoted_df)
                stats["items_after_limits"] = len(final_df)
            else:
                final_df = pd.DataFrame()
                stats["items_after_limits"] = 0

            # ========================================
            # PASO 7: GENERAR REPORTES
            # ========================================
            logger.info("\n[7/8] 📊 Generando reportes...")

            # Preparar DataFrames para reportes
            export_final = final_df
            ean_promos = (
                promoted_df[promoted_df["promotion_id"].notna()]
                if not promoted_df.empty and "promotion_id" in promoted_df.columns
                else pd.DataFrame()
            )
            export_status = duplicates_df if not duplicates_df.empty else pd.DataFrame()
            promotion_applied = ean_promos
            bill_duplicated = (
                duplicates_df[duplicates_df["estado"] == "duplicado"]
                if not duplicates_df.empty and "estado" in duplicates_df.columns
                else pd.DataFrame()
            )
            bill_without_products = pd.DataFrame()  # TODO: identificar tickets sin productos

            # Generar reportes
            report_files = self.report_service.generate_all_reports(
                date=process_date,
                export_final=export_final,
                ean_promos=ean_promos,
                export_status=export_status,
                promotion_applied=promotion_applied,
                bill_duplicated=bill_duplicated,
                bill_without_products=bill_without_products,
            )

            # Subir a S3
            if not dry_run:
                s3_urls = self.report_service.upload_reports_to_s3(report_files, process_date)
                logger.info(f"   ✅ Generados y subidos {len(s3_urls)} reportes a S3")
            else:
                s3_urls = []
                logger.info(f"   🔒 DRY-RUN: Reportes generados localmente pero NO subidos a S3")

            # ========================================
            # PASO 8: FINALIZAR
            # ========================================
            logger.info("\n[8/8] ✅ Finalizando...")

            # Actualizar estadísticas finales
            stats["tickets_processed"] = len(tickets_df)
            stats["tickets_approved"] = stats.get("tickets_unique", 0)
            stats["tickets_without_products"] = 0  # TODO
            stats["completed_at"] = datetime.now().isoformat()

            # Guardar batch run en DynamoDB moderation-batch-runs
            if not dry_run:
                self.moderation_repo.save_batch_run(stats, status="completed")
            else:
                logger.info(f"   🔒 DRY-RUN: NO se guardó batch run en moderation-batch-runs")

            # Imprimir resumen
            self.report_service.print_summary(stats)

            logger.info(f"\n{'='*60}")
            logger.info("🎉 PIPELINE COMPLETADO EXITOSAMENTE")
            logger.info(f"{'='*60}\n")

            return stats

        except Exception as e:
            logger.error(f"\n❌ ERROR EN PIPELINE: {e}")
            logger.exception(e)

            # Guardar error en DynamoDB moderation-batch-runs
            stats["error_message"] = str(e)
            stats["completed_at"] = datetime.now().isoformat()
            if not dry_run:
                self.moderation_repo.save_batch_run(stats, status="failed")
            else:
                logger.info(f"   🔒 DRY-RUN: NO se guardó error en moderation-batch-runs")

            raise
