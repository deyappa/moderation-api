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

    def _resolve_column(self, df: pd.DataFrame, possible_names: List[str], default: str = None) -> Optional[str]:
        """
        Resuelve dinámicamente qué columna usar de una lista de posibles nombres.

        Args:
            df: DataFrame donde buscar la columna
            possible_names: Lista de posibles nombres de columna (en orden de prioridad)
            default: Valor por defecto si no se encuentra ninguna

        Returns:
            Nombre de la columna encontrada o default
        """
        for col in possible_names:
            if col in df.columns:
                return col
        return default

    # Listas de posibles nombres de columnas (orden de prioridad)
    NAME_COLUMNS = ["product_name", "productName", "Nombre", "nombre", "name", "Name", "description", "descripcion", "itemName", "title"]
    EAN_COLUMNS = ["ean", "ean_normalized", "ean_x", "ean_y", "eanOriginal", "EAN", "barcode", "gtin", "codigo_barras"]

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
        # Resolver columna de EAN en el catálogo
        ean_col = self._resolve_column(catalog_df, self.EAN_COLUMNS)
        if ean_col is None:
            return None

        # Normalizar EAN para comparación (string, sin espacios)
        ean_normalized = str(ean).strip()
        catalog_ean_normalized = catalog_df[ean_col].astype(str).str.strip()

        matches = catalog_df[catalog_ean_normalized == ean_normalized]

        if matches.empty:
            return None

        # Retornar primera coincidencia
        match = matches.iloc[0]

        # Resolver columna de nombre para el resultado
        name_col = self._resolve_column(catalog_df, self.NAME_COLUMNS)

        return {
            "product_id": match.get("product_id", match.get("productId", None)),
            "product_name": match.get(name_col, "N/A") if name_col else "N/A",
            "brand": match.get("brand", match.get("marca", match.get("Marca", "N/A"))),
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

            # Resolver columnas dinámicamente
            name_col = self._resolve_column(self._catalog_df, self.NAME_COLUMNS)
            ean_col = self._resolve_column(self._catalog_df, self.EAN_COLUMNS)

            return {
                "product_id": matched_product.get(
                    "product_id", matched_product.get("productId", None)
                ),
                "product_name": matched_product.get(name_col, "N/A") if name_col else "N/A",
                "brand": matched_product.get("brand", matched_product.get("marca", matched_product.get("Marca", "N/A"))),
                "ean": matched_product.get(ean_col, None) if ean_col else None,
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

        # Columna de nombre puede variar - usar resolver dinámico
        name_col = self._resolve_column(catalog_df, self.NAME_COLUMNS)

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
        # ============== DIAGNÓSTICO - INICIO ==============
        logger.info("=" * 60)
        logger.info("🔍 DIAGNÓSTICO DE DATOS PARA MATCHING")
        logger.info("=" * 60)

        # Columnas disponibles
        logger.info(f"📋 items_df.columns: {items_df.columns.tolist()}")
        logger.info(f"📋 catalog_df.columns: {catalog_df.columns.tolist()}")
        logger.info(f"📊 items_df shape: {items_df.shape}")
        logger.info(f"📊 catalog_df shape: {catalog_df.shape}")

        # Detectar columnas de nombre (ampliado)
        possible_name_cols = ["product_name", "productName", "nombre", "name", "description", "descripcion", "itemName", "title"]
        found_name_cols = [col for col in possible_name_cols if col in items_df.columns]
        logger.info(f"🏷️  Columnas de nombre encontradas en items_df: {found_name_cols}")

        # Detectar columnas de EAN (ampliado)
        possible_ean_cols = ["ean", "ean_normalized", "eanOriginal", "barcode", "gtin", "EAN", "codigo_barras"]
        found_ean_cols = [col for col in possible_ean_cols if col in items_df.columns]
        logger.info(f"🔢 Columnas de EAN encontradas en items_df: {found_ean_cols}")

        # Lo mismo para catálogo
        found_catalog_name_cols = [col for col in possible_name_cols if col in catalog_df.columns]
        found_catalog_ean_cols = [col for col in possible_ean_cols if col in catalog_df.columns]
        logger.info(f"🏷️  Columnas de nombre en catalog_df: {found_catalog_name_cols}")
        logger.info(f"🔢 Columnas de EAN en catalog_df: {found_catalog_ean_cols}")

        # Análisis de datos vacíos
        logger.info("-" * 40)
        logger.info("📊 ANÁLISIS DE DATOS VACÍOS")

        for col in found_name_cols[:2]:  # Solo primeras 2 columnas encontradas
            empty_pct = (items_df[col].fillna("").astype(str).str.strip() == "").mean() * 100
            logger.info(f"   items_df['{col}'] vacíos: {empty_pct:.1f}%")
            # Mostrar samples no vacíos
            non_empty = items_df[col].dropna().astype(str).str.strip()
            non_empty = non_empty[non_empty != ""]
            if len(non_empty) > 0:
                logger.info(f"   Samples de '{col}': {non_empty.head(5).tolist()}")
            else:
                logger.warning(f"   ⚠️  TODAS las filas de '{col}' están vacías!")

        for col in found_ean_cols[:2]:
            empty_pct = (items_df[col].fillna("").astype(str).str.strip() == "").mean() * 100
            logger.info(f"   items_df['{col}'] vacíos: {empty_pct:.1f}%")
            non_empty = items_df[col].dropna().astype(str).str.strip()
            non_empty = non_empty[non_empty != ""]
            if len(non_empty) > 0:
                logger.info(f"   Samples de '{col}': {non_empty.head(5).tolist()}")

        # Tipos de datos de EAN (string vs numérico)
        if found_ean_cols:
            ean_col_check = found_ean_cols[0]
            logger.info(f"   Tipo de items_df['{ean_col_check}']: {items_df[ean_col_check].dtype}")
        if found_catalog_ean_cols:
            ean_col_check = found_catalog_ean_cols[0]
            logger.info(f"   Tipo de catalog_df['{ean_col_check}']: {catalog_df[ean_col_check].dtype}")

        logger.info("=" * 60)
        # ============== DIAGNÓSTICO - FIN ==============

        # Usar resolver dinámico para encontrar las columnas correctas
        name_col = self._resolve_column(items_df, self.NAME_COLUMNS)
        ean_col = self._resolve_column(items_df, self.EAN_COLUMNS)

        # Log de columnas elegidas
        logger.info(f"⚙️  Columna de nombre elegida: '{name_col}' (existe: {name_col is not None})")
        logger.info(f"⚙️  Columna de EAN elegida: '{ean_col}' (existe: {ean_col is not None})")

        if name_col is None:
            logger.error("❌ No se encontró columna de nombre en items_df. Columnas disponibles: %s", items_df.columns.tolist())
            return pd.DataFrame()

        total_items = len(items_df)
        logger.info(f"   🔄 Procesando {total_items} items para matching (BATCH MODE)...")

        # Inicializar resultados con valores por defecto
        results = []
        for idx in items_df.index:
            results.append({
                "original_index": idx,
                "input_ean": None,
                "input_name": "",
                "matched": False,
                "product_id": None,
                "matched_name": None,
                "matched_brand": None,
                "matched_ean": None,
                "match_method": None,
                "match_confidence": 0,
                "match_score": 0.0,
            })

        # Crear mapeo de índice original a posición en results
        idx_to_pos = {idx: pos for pos, idx in enumerate(items_df.index)}

        # Extraer nombres y EANs
        names = items_df[name_col].fillna("").astype(str).str.strip().tolist()
        eans = items_df[ean_col].fillna("").astype(str).str.strip().tolist() if ean_col else [""] * total_items

        # Actualizar input_ean e input_name en results
        for pos, (idx, name, ean) in enumerate(zip(items_df.index, names, eans)):
            results[pos]["input_ean"] = ean if ean else None
            results[pos]["input_name"] = name

        matched_count = 0
        ean_matched = 0
        embedding_matched = 0

        # ============== PASO 1: Matching por EAN (batch) ==============
        catalog_ean_col = self._resolve_column(catalog_df, self.EAN_COLUMNS)
        catalog_name_col = self._resolve_column(catalog_df, self.NAME_COLUMNS)

        if catalog_ean_col:
            logger.info("   🔢 Paso 1: Matching por EAN...")
            catalog_ean_normalized = catalog_df[catalog_ean_col].astype(str).str.strip()
            ean_lookup = {}
            for cat_idx, cat_ean in enumerate(catalog_ean_normalized):
                if cat_ean and cat_ean not in ean_lookup:
                    ean_lookup[cat_ean] = cat_idx

            for pos, ean in enumerate(eans):
                if ean and ean in ean_lookup:
                    cat_idx = ean_lookup[ean]
                    matched_product = catalog_df.iloc[cat_idx]
                    results[pos].update({
                        "matched": True,
                        "product_id": matched_product.get("product_id", matched_product.get("productId", None)),
                        "matched_name": matched_product.get(catalog_name_col, "N/A") if catalog_name_col else "N/A",
                        "matched_brand": matched_product.get("brand", matched_product.get("marca", matched_product.get("Marca", "N/A"))),
                        "matched_ean": ean,
                        "match_method": "ean_exact",
                        "match_confidence": 100,
                        "match_score": 1.0,
                    })
                    matched_count += 1
                    ean_matched += 1

            logger.info(f"      ✅ EAN matches: {ean_matched}")
        else:
            logger.info("   ⚠️  Catálogo sin columna EAN, saltando matching por EAN")

        # ============== PASO 2: Matching por embeddings (batch) ==============
        # Identificar items sin match que necesitan embedding
        pending_indices = [pos for pos, r in enumerate(results) if not r["matched"] and names[pos]]

        if pending_indices:
            logger.info(f"   🧠 Paso 2: Matching por embeddings ({len(pending_indices)} items pendientes)...")

            # Construir índice FAISS si no existe
            self._build_faiss_index()
            self._load_embedding_model()

            if self._faiss_index is not None and self._embedding_model is not None:
                try:
                    import faiss

                    # Obtener nombres pendientes
                    pending_names = [names[pos] for pos in pending_indices]

                    # Encode en BATCH (la optimización clave!)
                    logger.info(f"      📥 Encoding {len(pending_names)} nombres en batch...")
                    query_embeddings = self._embedding_model.encode(
                        pending_names,
                        batch_size=128,
                        convert_to_numpy=True,
                        normalize_embeddings=True,
                        show_progress_bar=True
                    ).astype("float32")

                    # Búsqueda en FAISS en batch
                    logger.info(f"      🔍 Buscando en FAISS...")
                    min_confidence = 0.70
                    distances, indices = self._faiss_index.search(query_embeddings, 1)

                    # Procesar resultados
                    for i, pos in enumerate(pending_indices):
                        best_distance = distances[i][0]
                        best_idx = indices[i][0]
                        confidence = float(best_distance) * 100

                        if confidence >= (min_confidence * 100):
                            matched_product = self._catalog_df.iloc[best_idx]
                            cat_name_col = self._resolve_column(self._catalog_df, self.NAME_COLUMNS)
                            cat_ean_col = self._resolve_column(self._catalog_df, self.EAN_COLUMNS)

                            results[pos].update({
                                "matched": True,
                                "product_id": matched_product.get("product_id", matched_product.get("productId", None)),
                                "matched_name": matched_product.get(cat_name_col, "N/A") if cat_name_col else "N/A",
                                "matched_brand": matched_product.get("brand", matched_product.get("marca", matched_product.get("Marca", "N/A"))),
                                "matched_ean": matched_product.get(cat_ean_col, None) if cat_ean_col else None,
                                "match_method": "embedding_faiss",
                                "match_confidence": int(confidence),
                                "match_score": float(best_distance),
                            })
                            matched_count += 1
                            embedding_matched += 1

                    logger.info(f"      ✅ Embedding matches: {embedding_matched}")

                except Exception as e:
                    logger.error(f"❌ Error en batch embedding matching: {e}")
            else:
                logger.warning("   ⚠️  Modelo de embeddings o índice FAISS no disponible")

        not_matched_count = total_items - matched_count

        # Log resumen
        logger.info(f"   ✅ Matching completado: {matched_count}/{total_items} productos matched ({not_matched_count} sin match)")
        logger.info(f"      - Por EAN: {ean_matched}")
        logger.info(f"      - Por embeddings: {embedding_matched}")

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
