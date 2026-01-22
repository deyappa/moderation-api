"""
Servicio para generar reportes Excel
"""
import os
from datetime import datetime
from typing import Dict, List
import pandas as pd
import boto3
from io import BytesIO

from src.config.logger import logger
from src.config.settings import settings


class ReportGeneratorService:
    """Servicio para generar reportes Excel"""

    def __init__(self):
        # Usar profile SSO si está configurado, sino usar access keys
        if settings.aws_profile:
            session = boto3.Session(
                profile_name=settings.aws_profile, region_name=settings.aws_region
            )
            self.s3_client = session.client("s3")
        elif settings.aws_access_key_id and settings.aws_secret_access_key:
            self.s3_client = boto3.client(
                "s3",
                region_name=settings.aws_region,
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
            )
        else:
            # Usar credenciales por defecto del sistema
            self.s3_client = boto3.client("s3", region_name=settings.aws_region)

    def generate_all_reports(
        self,
        date: str,
        export_final: pd.DataFrame,
        ean_promos: pd.DataFrame,
        export_status: pd.DataFrame,
        promotion_applied: pd.DataFrame,
        bill_duplicated: pd.DataFrame,
        bill_without_products: pd.DataFrame,
        output_dir: str = "./output",
    ) -> Dict[str, str]:
        """
        Genera todos los reportes Excel

        Args:
            date: Fecha en formato YYYY-MM-DD
            export_final: DataFrame export final
            ean_promos: DataFrame EANs con promociones
            export_status: DataFrame con estados
            promotion_applied: DataFrame con promociones aplicadas
            bill_duplicated: DataFrame con duplicados
            bill_without_products: DataFrame sin productos
            output_dir: Directorio de salida local

        Returns:
            Dict con nombres de archivos generados
        """
        logger.info(f"📊 Generando reportes para {date}...")

        # Crear directorio de salida
        date_formatted = date.replace("-", "_")
        output_path = os.path.join(output_dir, date_formatted)
        os.makedirs(output_path, exist_ok=True)

        reports = {
            "export_final": (export_final, f"export_final_{date_formatted}.xlsx"),
            "ean_promos": (ean_promos, f"ean_promos_{date_formatted}.xlsx"),
            "export_status": (export_status, f"export_status_{date_formatted}.xlsx"),
            "promotion_applied": (promotion_applied, f"promotion_applied_{date_formatted}.xlsx"),
            "bill_duplicated": (bill_duplicated, f"bill_duplicated_{date_formatted}.xlsx"),
            "bill_without_products": (
                bill_without_products,
                f"bill_without_identified_products_{date_formatted}.xlsx",
            ),
        }

        generated_files = {}

        for report_name, (df, filename) in reports.items():
            if df.empty:
                logger.warning(f"⚠️  {report_name} está vacío, omitiendo...")
                continue

            filepath = os.path.join(output_path, filename)

            try:
                # Generar Excel
                df.to_excel(filepath, index=False, engine="openpyxl")
                logger.info(f"✅ Generado: {filename} ({len(df)} filas)")
                generated_files[report_name] = filepath

            except Exception as e:
                logger.error(f"❌ Error generando {filename}: {e}")

        logger.info(f"✅ Generados {len(generated_files)} reportes en {output_path}")

        return generated_files

    def upload_reports_to_s3(self, file_paths: Dict[str, str], date: str) -> Dict[str, str]:
        """
        Sube reportes a S3

        Args:
            file_paths: Dict con paths de archivos locales
            date: Fecha en formato YYYY-MM-DD

        Returns:
            Dict con URLs de S3
        """
        logger.info(f"☁️  Subiendo {len(file_paths)} reportes a S3...")

        s3_urls = {}
        bucket = settings.s3_reports_bucket

        for report_name, filepath in file_paths.items():
            filename = os.path.basename(filepath)
            s3_key = f"reports/{date}/{filename}"

            try:
                self.s3_client.upload_file(filepath, bucket, s3_key)

                s3_url = f"s3://{bucket}/{s3_key}"
                s3_urls[report_name] = s3_url
                logger.info(f"✅ Subido: {filename} -> {s3_url}")

            except Exception as e:
                logger.error(f"❌ Error subiendo {filename}: {e}")

        logger.info(f"✅ Subidos {len(s3_urls)} reportes a S3")

        return s3_urls

    def generate_summary_report(self, date: str, stats: Dict) -> pd.DataFrame:
        """
        Genera reporte resumen

        Args:
            date: Fecha procesada
            stats: Estadísticas del procesamiento

        Returns:
            DataFrame con resumen
        """
        summary = pd.DataFrame(
            [
                {
                    "fecha": date,
                    "tickets_procesados": stats.get("tickets_processed", 0),
                    "tickets_aprobados": stats.get("tickets_approved", 0),
                    "tickets_duplicados": stats.get("tickets_duplicated", 0),
                    "tickets_sin_productos": stats.get("tickets_without_products", 0),
                    "eans_normalizados": stats.get("eans_normalized", 0),
                    "eans_validos": stats.get("eans_valid", 0),
                    "productos_matched": stats.get("products_matched", 0),
                    "promociones_aplicadas": stats.get("promotions_applied", 0),
                    "total_promociones": stats.get("total_promotion_amount", 0),
                    "procesado_en": datetime.utcnow().isoformat(),
                }
            ]
        )

        return summary

    def print_summary(self, stats: Dict):
        """
        Imprime resumen en consola con formato bonito

        Args:
            stats: Estadísticas del procesamiento
        """
        from rich.console import Console
        from rich.table import Table

        console = Console()

        table = Table(title="📊 Resumen del Procesamiento", show_header=True)
        table.add_column("Métrica", style="cyan")
        table.add_column("Valor", style="green", justify="right")

        table.add_row("Tickets procesados", str(stats.get("tickets_processed", 0)))
        table.add_row("Tickets aprobados", str(stats.get("tickets_approved", 0)))
        table.add_row("Duplicados detectados", str(stats.get("tickets_duplicated", 0)))
        table.add_row("Sin productos", str(stats.get("tickets_without_products", 0)))
        table.add_row("", "")
        table.add_row("EANs normalizados", str(stats.get("eans_normalized", 0)))
        table.add_row("EANs válidos", str(stats.get("eans_valid", 0)))
        table.add_row("", "")
        table.add_row("Productos matched", str(stats.get("products_matched", 0)))
        table.add_row("Promociones aplicadas", str(stats.get("promotions_applied", 0)))
        table.add_row("Total promociones", f"${stats.get('total_promotion_amount', 0):,.2f}")

        console.print()
        console.print(table)
        console.print()
