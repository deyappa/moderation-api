"""
Servicio avanzado de matching de productos usando embeddings y FAISS
"""
from typing import List, Dict, Optional, Tuple
import numpy as np
import pandas as pd
from rapidfuzz import fuzz

from src.config.logger import logger
from src.services.embedding_service import EmbeddingService

# Lazy import para sentence-transformers (modelo pesado)
_sentence_transformer_model = None


class ProductMatchingAdvancedService:
    """
    Matching avanzado de productos usando:
    1. Matching por EAN (exacto)
    2. Matching por embeddings + FAISS (semántico)
    3. Matching por fuzzy string (fallback)
    """

    def __init__(self, embedding_service: Optional[EmbeddingService] = None):
        self.embedding_service = embedding_service or EmbeddingService()
        self._faiss_index = None
        self._catalog_df = None
        self._embedding_model = None
        self._embedding_dim = None
        self._faiss_build_failed = False  # Flag para evitar logs repetitivos
        self._embedding_error_logged = False  # Flag para evitar logs repetitivos de errores de embedding
        self._sentence_transformers_available = self._check_sentence_transformers()

    def _check_sentence_transformers(self) -> bool:
        """Verifica si sentence-transformers está disponible"""
        try:
            import sentence_transformers
            return True
        except ImportError:
            return False

    def _load_embedding_model(self):
        """
        Carga modelo de sentence-transformers para generar embeddings
        """
        if self._embedding_model is not None:
            return  # Ya está cargado

        try:
            from sentence_transformers import SentenceTransformer

            logger.info("📥 Cargando modelo de embeddings...")

            # Usar el mismo modelo con el que se generó el catálogo de embeddings
            # El catálogo usa paraphrase-multilingual-mpnet-base-v2 (768 dims)
            # IMPORTANTE: Si cambias este modelo, debes regenerar el catálogo
            model_name = "paraphrase-multilingual-mpnet-base-v2"

            self._embedding_model = SentenceTransformer(model_name)
            self._embedding_dim = self._embedding_model.get_sentence_embedding_dimension()

            logger.info(f"✅ Modelo de embeddings cargado: {model_name} (dim={self._embedding_dim})")

        except ImportError:
            logger.error("❌ sentence-transformers no está instalado")
            self._embedding_model = None
        except Exception as e:
            logger.error(f"❌ Error cargando modelo de embeddings: {e}")
            self._embedding_model = None

    def _build_faiss_index(self):
        """
        Construye índice FAISS para búsqueda vectorial rápida
        """
        if self._faiss_index is not None:
            return  # Ya está construido

        if self._faiss_build_failed:
            return  # Ya falló antes, no reintentar

        # Verificar que sentence-transformers esté disponible antes de continuar
        if not self._sentence_transformers_available:
            logger.warning("⚠️  sentence-transformers no está instalado. Instala con: pip install sentence-transformers")
            self._faiss_build_failed = True
            return

        catalog = self.embedding_service.get_catalog_embeddings()
        if catalog is None or catalog.empty:
            logger.warning("⚠️  No se pudo cargar catálogo con embeddings")
            self._faiss_build_failed = True
            return

        try:
            import faiss
        except ImportError:
            logger.error("❌ FAISS no está instalado. Instala con: pip install faiss-cpu")
            self._faiss_build_failed = True
            return

        # Extraer embeddings del catálogo
        # El DataFrame tiene una columna 'emb' con arrays numpy
        embedding_col = "emb" if "emb" in catalog.columns else "embedding"
        if embedding_col not in catalog.columns:
            logger.error(f"❌ Catálogo no tiene columna de embeddings (buscando 'emb' o 'embedding')")
            self._faiss_build_failed = True
            return

        embeddings = np.vstack(catalog[embedding_col].values).astype("float32")

        # Crear índice FAISS (IndexFlatIP para similitud coseno)
        dimension = embeddings.shape[1]

        # Normalizar embeddings para usar producto interno como similitud coseno
        faiss.normalize_L2(embeddings)

        # Crear índice
        self._faiss_index = faiss.IndexFlatIP(dimension)
        self._faiss_index.add(embeddings)

        self._catalog_df = catalog.reset_index(drop=True)
        self._embedding_dim = dimension

        logger.info(f"✅ Índice FAISS construido: {len(catalog)} productos, dim={dimension}")

    def match_by_ean(self, ean: str, catalog_df: pd.DataFrame) -> Optional[Dict]:
        """
        Matching exacto por EAN

        Args:
            ean: EAN normalizado
            catalog_df: DataFrame del catálogo

        Returns:
            Dict con información del producto matched o None
        """
        if "ean" not in catalog_df.columns:
            return None

        matches = catalog_df[catalog_df["ean"] == ean]

        if matches.empty:
            return None

        # Retornar primera coincidencia
        match = matches.iloc[0]

        return {
            "product_id": match.get("product_id", match.get("productId", None)),
            "product_name": match.get(
                "product_name", match.get("nombre", match.get("name", "N/A"))
            ),
            "brand": match.get("brand", match.get("marca", "N/A")),
            "ean": ean,
            "match_method": "ean_exact",
            "match_confidence": 100,
            "match_score": 1.0,
        }

    def match_by_embedding(
        self, product_name: str, top_k: int = 5, min_confidence: float = 0.70
    ) -> Optional[Dict]:
        """
        Matching usando embeddings y FAISS

        Args:
            product_name: Nombre del producto a buscar
            top_k: Número de resultados más similares a considerar
            min_confidence: Confianza mínima (0-1) para considerar válido

        Returns:
            Dict con información del producto matched o None
        """
        # Construir índice si no existe
        self._build_faiss_index()

        if self._faiss_index is None or self._catalog_df is None:
            return None

        # Cargar modelo de embeddings si no existe
        self._load_embedding_model()

        if self._embedding_model is None:
            logger.debug("⚠️  Modelo de embeddings no disponible, saltando matching semántico")
            return None

        try:
            import faiss
        except ImportError:
            return None

        # Generar embedding del texto de búsqueda
        try:
            query_embedding = self._embedding_model.encode(
                [product_name], convert_to_numpy=True, normalize_embeddings=True
            ).astype("float32")

            # Búsqueda en FAISS
            # distances son similitudes coseno (0-1, mayor es mejor)
            distances, indices = self._faiss_index.search(query_embedding, top_k)

            # Obtener el mejor match
            best_distance = distances[0][0]
            best_idx = indices[0][0]

            # Convertir distancia FAISS (similitud coseno) a confidence (0-100)
            confidence = float(best_distance) * 100

            if confidence < (min_confidence * 100):
                return None

            # Obtener producto del catálogo
            matched_product = self._catalog_df.iloc[best_idx]

            return {
                "product_id": matched_product.get(
                    "product_id", matched_product.get("productId", None)
                ),
                "product_name": matched_product.get(
                    "product_name",
                    matched_product.get("nombre", matched_product.get("name", "N/A")),
                ),
                "brand": matched_product.get("brand", matched_product.get("marca", "N/A")),
                "ean": matched_product.get("ean", None),
                "match_method": "embedding_faiss",
                "match_confidence": int(confidence),
                "match_score": float(best_distance),
                "similarity_score": float(best_distance),
                "top_k_distances": distances[0].tolist()[:3],  # Top 3 para debugging
            }

        except Exception as e:
            # Solo loguear el error una vez para evitar spam
            if not self._embedding_error_logged:
                logger.error(f"❌ Error en matching por embedding: {e}")
                self._embedding_error_logged = True
            return None

    def match_by_fuzzy(
        self, product_name: str, catalog_df: pd.DataFrame, min_score: int = 85
    ) -> Optional[Dict]:
        """
        Matching usando fuzzy string matching (fallback)

        Args:
            product_name: Nombre del producto
            catalog_df: DataFrame del catálogo
            min_score: Score mínimo (0-100) para considerar match

        Returns:
            Dict con información del producto matched o None
        """
        if catalog_df.empty:
            return None

        # Columna de nombre puede variar
        name_col = None
        for col in ["product_name", "nombre", "name", "descripcion"]:
            if col in catalog_df.columns:
                name_col = col
                break

        if name_col is None:
            return None

        # Calcular similitud con cada producto del catálogo
        catalog_df = catalog_df.copy()
        catalog_df["fuzzy_score"] = catalog_df[name_col].apply(
            lambda x: fuzz.token_set_ratio(product_name.lower(), str(x).lower())
        )

        # Ordenar por score y obtener el mejor
        best_match = catalog_df.nlargest(1, "fuzzy_score").iloc[0]

        if best_match["fuzzy_score"] < min_score:
            return None

        return {
            "product_id": best_match.get("product_id", best_match.get("productId", None)),
            "product_name": best_match.get(name_col, "N/A"),
            "brand": best_match.get("brand", best_match.get("marca", "N/A")),
            "ean": best_match.get("ean", None),
            "match_method": "fuzzy",
            "match_confidence": int(best_match["fuzzy_score"]),
            "match_score": best_match["fuzzy_score"] / 100.0,
        }

    def match_product(
        self,
        ean: Optional[str],
        product_name: str,
        catalog_df: pd.DataFrame,
        use_fuzzy_fallback: bool = True,
    ) -> Optional[Dict]:
        """
        Matching inteligente usando cascada de métodos:
        1. EAN exacto (si disponible)
        2. Embeddings + FAISS
        3. Fuzzy matching (fallback)

        Args:
            ean: EAN normalizado (puede ser None)
            product_name: Nombre del producto
            catalog_df: DataFrame del catálogo
            use_fuzzy_fallback: Si True, usa fuzzy como último recurso

        Returns:
            Dict con información del match o None
        """
        # Método 1: Matching por EAN (prioritario)
        if ean and pd.notna(ean) and ean.strip():
            match = self.match_by_ean(ean, catalog_df)
            if match:
                return match

        # Método 2: Matching por embeddings (semántico)
        match = self.match_by_embedding(product_name)
        if match:
            return match

        # Método 3: Fuzzy matching (fallback)
        if use_fuzzy_fallback:
            match = self.match_by_fuzzy(product_name, catalog_df, min_score=85)
            if match:
                return match

        return None

    def match_products_batch(
        self, items_df: pd.DataFrame, catalog_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Hace matching para un batch de productos

        Args:
            items_df: DataFrame con items a procesar
                Debe tener: ean, product_name (o nombre)
            catalog_df: DataFrame del catálogo

        Returns:
            DataFrame con resultados del matching
        """
        results = []
        matched_count = 0
        not_matched_count = 0

        name_col = "product_name" if "product_name" in items_df.columns else "nombre"
        ean_col = "ean" if "ean" in items_df.columns else "ean_normalized"

        total_items = len(items_df)
        logger.info(f"   🔄 Procesando {total_items} items para matching...")

        for idx, row in items_df.iterrows():
            ean = row.get(ean_col, None)
            product_name = row.get(name_col, "")

            match = self.match_product(ean, product_name, catalog_df)

            result = {
                "original_index": idx,
                "input_ean": ean,
                "input_name": product_name,
            }

            if match:
                matched_count += 1
                result.update(
                    {
                        "matched": True,
                        "product_id": match["product_id"],
                        "matched_name": match["product_name"],
                        "matched_brand": match["brand"],
                        "matched_ean": match["ean"],
                        "match_method": match["match_method"],
                        "match_confidence": match["match_confidence"],
                        "match_score": match["match_score"],
                    }
                )
            else:
                not_matched_count += 1
                result.update(
                    {
                        "matched": False,
                        "product_id": None,
                        "matched_name": None,
                        "matched_brand": None,
                        "matched_ean": None,
                        "match_method": None,
                        "match_confidence": 0,
                        "match_score": 0.0,
                    }
                )

            results.append(result)

        # Log resumen al final en lugar de cada item
        logger.info(f"   ✅ Matching completado: {matched_count}/{total_items} productos matched ({not_matched_count} sin match)")

        return pd.DataFrame(results)

    def get_stats(self) -> Dict:
        """
        Obtiene estadísticas del servicio

        Returns:
            Dict con estadísticas
        """
        return {
            "faiss_index_built": self._faiss_index is not None,
            "catalog_loaded": self._catalog_df is not None,
            "catalog_size": len(self._catalog_df) if self._catalog_df is not None else 0,
            "embedding_model_loaded": self._embedding_model is not None,
            "embedding_dimension": self._embedding_dim,
        }

    def preload_model(self):
        """
        Pre-carga modelo de embeddings y construye índice FAISS

        Útil para llamar al inicio del pipeline para evitar delay en primer match
        """
        logger.info("🚀 Pre-cargando modelo de embeddings y construyendo índice FAISS...")

        # Cargar modelo
        self._load_embedding_model()

        # Construir índice
        self._build_faiss_index()

        if self._embedding_model and self._faiss_index:
            logger.info("✅ Modelo y índice pre-cargados correctamente")
            return True
        else:
            logger.warning("⚠️  No se pudo pre-cargar modelo o índice")
            return False
