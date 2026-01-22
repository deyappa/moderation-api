"""
Servicio para cargar y gestionar embeddings y modelos ML desde S3
"""
import pickle
import tempfile
from pathlib import Path
from typing import Optional, Dict, Any
import pandas as pd

import boto3
from botocore.exceptions import ClientError

from src.config.logger import logger
from src.config.settings import settings


class EmbeddingService:
    """Servicio para cargar embeddings y modelos ML desde S3 con cache local"""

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
        self.bucket = settings.s3_assets_bucket

        # Cache local en memoria
        self._catalog_embeddings: Optional[pd.DataFrame] = None
        self._matched_filtrado: Optional[pd.DataFrame] = None
        self._brand_classifier: Optional[Any] = None
        self._scaler_embeddings: Optional[Any] = None
        self._buenos_dias_catalog: Optional[pd.DataFrame] = None

        # Directorio temporal para archivos descargados
        self._temp_dir = Path(tempfile.gettempdir()) / "deyappa_moderation"
        self._temp_dir.mkdir(exist_ok=True)

    def _download_from_s3(self, s3_key: str, local_path: Path) -> bool:
        """
        Descarga archivo desde S3

        Args:
            s3_key: Ruta del archivo en S3 (ej: 'assets/file.pkl')
            local_path: Ruta local donde guardar

        Returns:
            True si se descargó exitosamente, False en caso contrario
        """
        try:
            logger.info(f"📥 Descargando {s3_key} desde S3...")
            self.s3_client.download_file(self.bucket, s3_key, str(local_path))
            logger.info(f"   ✅ Descargado a {local_path}")
            return True
        except ClientError as e:
            logger.error(f"   ❌ Error descargando {s3_key}: {e}")
            return False

    def _load_pickle(self, s3_key: str, cache_name: str) -> Optional[Any]:
        """
        Carga archivo pickle desde S3 (con cache local en disco)

        Args:
            s3_key: Ruta en S3
            cache_name: Nombre del archivo cache local

        Returns:
            Objeto deserializado o None si falla
        """
        local_path = self._temp_dir / cache_name

        # Si no existe localmente, descargar
        if not local_path.exists():
            if not self._download_from_s3(s3_key, local_path):
                return None

        # Cargar desde archivo local
        try:
            logger.info(f"📦 Cargando {cache_name}...")
            with open(local_path, "rb") as f:
                obj = pickle.load(f)
            logger.info(f"   ✅ Cargado correctamente")
            return obj
        except Exception as e:
            logger.error(f"   ❌ Error cargando {cache_name}: {e}")
            return None

    def _load_excel(self, s3_key: str, cache_name: str) -> Optional[pd.DataFrame]:
        """
        Carga archivo Excel desde S3 (con cache local en disco)

        Args:
            s3_key: Ruta en S3
            cache_name: Nombre del archivo cache local

        Returns:
            DataFrame o None si falla
        """
        local_path = self._temp_dir / cache_name

        # Si no existe localmente, descargar
        if not local_path.exists():
            if not self._download_from_s3(s3_key, local_path):
                return None

        # Cargar desde archivo local
        try:
            logger.info(f"📊 Cargando {cache_name}...")
            df = pd.read_excel(local_path)
            logger.info(f"   ✅ Cargado: {len(df)} filas")
            return df
        except Exception as e:
            logger.error(f"   ❌ Error cargando {cache_name}: {e}")
            return None

    def get_catalog_embeddings(self, force_reload: bool = False) -> Optional[pd.DataFrame]:
        """
        Obtiene catálogo de productos con embeddings

        Args:
            force_reload: Si True, recarga desde S3 aunque esté en cache

        Returns:
            DataFrame con columnas: ean, nombre, embedding, etc.
        """
        if self._catalog_embeddings is None or force_reload:
            self._catalog_embeddings = self._load_pickle(
                "catalogs/df_catalogo_embeddings.pkl", "df_catalogo_embeddings.pkl"
            )

        return self._catalog_embeddings

    def get_matched_filtrado(self, force_reload: bool = False) -> Optional[pd.DataFrame]:
        """
        Obtiene DataFrame de productos ya matched y filtrados

        Args:
            force_reload: Si True, recarga desde S3 aunque esté en cache

        Returns:
            DataFrame con productos matched
        """
        if self._matched_filtrado is None or force_reload:
            self._matched_filtrado = self._load_pickle(
                "catalogs/df_matched_filtrado.pkl", "df_matched_filtrado.pkl"
            )

        return self._matched_filtrado

    def get_brand_classifier(self, force_reload: bool = False) -> Optional[Any]:
        """
        Obtiene modelo XGBoost para clasificación de marcas

        Args:
            force_reload: Si True, recarga desde S3 aunque esté en cache

        Returns:
            Modelo XGBoost entrenado
        """
        if self._brand_classifier is None or force_reload:
            self._brand_classifier = self._load_pickle(
                "models/brand_classifier_xgb.pkl", "brand_classifier_xgb.pkl"
            )

        return self._brand_classifier

    def get_scaler_embeddings(self, force_reload: bool = False) -> Optional[Any]:
        """
        Obtiene scaler para normalizar embeddings

        Args:
            force_reload: Si True, recarga desde S3 aunque esté en cache

        Returns:
            Scaler (StandardScaler o similar)
        """
        if self._scaler_embeddings is None or force_reload:
            self._scaler_embeddings = self._load_pickle(
                "models/scaler_embeddings.pkl", "scaler_embeddings.pkl"
            )

        return self._scaler_embeddings

    def get_buenos_dias_catalog(self, force_reload: bool = False) -> Optional[pd.DataFrame]:
        """
        Obtiene catálogo específico de Buenos Días desde Excel

        Args:
            force_reload: Si True, recarga desde S3 aunque esté en cache

        Returns:
            DataFrame con catálogo Buenos Días
        """
        if self._buenos_dias_catalog is None or force_reload:
            # Usar el catálogo más reciente de Buenos Días
            self._buenos_dias_catalog = self._load_excel(
                "catalogs/buenos_dias/2026-01.xlsx", "buenos_dias_catalog.xlsx"
            )

        return self._buenos_dias_catalog

    def preload_all(self) -> Dict[str, bool]:
        """
        Pre-carga todos los archivos desde S3 en paralelo

        Returns:
            Dict con status de cada archivo
        """
        logger.info("\n🚀 Pre-cargando todos los assets desde S3...\n")

        results = {
            "catalog_embeddings": self.get_catalog_embeddings() is not None,
            "matched_filtrado": self.get_matched_filtrado() is not None,
            "brand_classifier": self.get_brand_classifier() is not None,
            "scaler_embeddings": self.get_scaler_embeddings() is not None,
            "buenos_dias_catalog": self.get_buenos_dias_catalog() is not None,
        }

        # Resumen
        success_count = sum(results.values())
        total_count = len(results)

        logger.info(f"\n📊 Resumen de carga: {success_count}/{total_count} archivos cargados")

        if success_count < total_count:
            logger.warning(f"⚠️  Algunos archivos no se pudieron cargar:")
            for name, success in results.items():
                if not success:
                    logger.warning(f"   ❌ {name}")

        return results

    def clear_cache(self):
        """Limpia cache en memoria (útil para testing)"""
        self._catalog_embeddings = None
        self._matched_filtrado = None
        self._brand_classifier = None
        self._scaler_embeddings = None
        self._buenos_dias_catalog = None
        logger.info("🧹 Cache en memoria limpiado")

    def clear_disk_cache(self):
        """Limpia archivos temporales en disco"""
        import shutil

        if self._temp_dir.exists():
            shutil.rmtree(self._temp_dir)
            self._temp_dir.mkdir(exist_ok=True)
            logger.info(f"🧹 Cache en disco limpiado: {self._temp_dir}")

    def get_cache_info(self) -> Dict[str, Any]:
        """
        Obtiene información sobre el estado del cache

        Returns:
            Dict con información de cada archivo
        """
        info = {
            "catalog_embeddings": {
                "in_memory": self._catalog_embeddings is not None,
                "on_disk": (self._temp_dir / "df_catalogo_embeddings.pkl").exists(),
                "rows": len(self._catalog_embeddings)
                if self._catalog_embeddings is not None
                else 0,
            },
            "matched_filtrado": {
                "in_memory": self._matched_filtrado is not None,
                "on_disk": (self._temp_dir / "df_matched_filtrado.pkl").exists(),
                "rows": len(self._matched_filtrado) if self._matched_filtrado is not None else 0,
            },
            "brand_classifier": {
                "in_memory": self._brand_classifier is not None,
                "on_disk": (self._temp_dir / "brand_classifier_xgb.pkl").exists(),
            },
            "scaler_embeddings": {
                "in_memory": self._scaler_embeddings is not None,
                "on_disk": (self._temp_dir / "scaler_embeddings.pkl").exists(),
            },
            "buenos_dias_catalog": {
                "in_memory": self._buenos_dias_catalog is not None,
                "on_disk": (self._temp_dir / "buenos_dias_catalog.xlsx").exists(),
                "rows": len(self._buenos_dias_catalog)
                if self._buenos_dias_catalog is not None
                else 0,
            },
            "temp_dir": str(self._temp_dir),
        }

        return info
