"""
Configuración de la aplicación usando Pydantic Settings
"""
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración de la aplicación"""

    # Application
    app_name: str = "deyappa-moderation"
    environment: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"

    # AWS Configuration
    aws_region: str = "us-east-1"
    aws_profile: str = ""  # Profile de AWS (SSO)
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""

    # DynamoDB Tables - Existentes (backend-sls)
    dynamodb_bills_table: str = "bills"
    dynamodb_items_table: str = "prod_prod"
    dynamodb_promotions_table: str = "promotions"
    dynamodb_brands_table: str = "brands"
    dynamodb_headers_table: str = "headers"

    # DynamoDB Tables - Moderación (nuevas)
    dynamodb_moderation_results_table: str = "moderation-results"
    dynamodb_moderation_audit_table: str = "moderation-audit-log"
    dynamodb_moderation_batches_table: str = "moderation-batch-runs"

    # S3 Buckets
    s3_assets_bucket: str = "deyappa-moderation-assets"
    s3_reports_bucket: str = "deyappa-moderation-reports"

    # Processing Configuration
    default_process_date: str = "auto"
    promotions_end_date: str = "2026-01-31"

    # Moderation Settings
    duplicate_threshold_products: int = 90
    duplicate_threshold_keys: int = 85
    validate_date: bool = False
    product_match_confidence: int = 50

    # DynamoDB Performance Settings
    dynamodb_max_workers: int = 20  # Número de threads para queries paralelas
    dynamodb_retry_attempts: int = 3  # Intentos de retry con backoff
    dynamodb_retry_base_delay: float = 0.5  # Delay base en segundos para backoff exponencial

    # Buenos Días Settings
    buenos_dias_cuit: str = "30-54625555-5"

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )


# Instancia global de settings
settings = Settings()
