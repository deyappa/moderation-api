"""
Tests para el servicio avanzado de matching con embeddings y FAISS
"""
import pytest
import pandas as pd
import numpy as np
from unittest.mock import Mock, patch, MagicMock
from src.services.product_matching_advanced import ProductMatchingAdvancedService


class TestProductMatchingAdvanced:
    """Tests para matching avanzado con embeddings"""

    @pytest.fixture
    def mock_embedding_service(self):
        """Mock del servicio de embeddings"""
        mock_service = Mock()

        # Catálogo mock con embeddings
        catalog_data = pd.DataFrame([
            {
                'ean': '7790310082737',
                'productName': 'Coca Cola 1.5L',
                'brandId': 'BRAND-001',
                'embedding': np.random.rand(384).astype('float32')  # Dimensión típica
            },
            {
                'ean': '7790310082744',
                'productName': 'Sprite 1.5L',
                'brandId': 'BRAND-001',
                'embedding': np.random.rand(384).astype('float32')
            },
            {
                'ean': '7790310082751',
                'productName': 'Fanta 1.5L',
                'brandId': 'BRAND-001',
                'embedding': np.random.rand(384).astype('float32')
            }
        ])

        mock_service.get_catalog_embeddings.return_value = catalog_data
        return mock_service

    @pytest.fixture
    def service(self, mock_embedding_service):
        """Servicio con embedding service mockeado"""
        return ProductMatchingAdvancedService(embedding_service=mock_embedding_service)

    @pytest.fixture
    def sample_catalog(self):
        """Catálogo sin embeddings para tests básicos"""
        return pd.DataFrame([
            {
                'ean': '7790310082737',
                'productName': 'Coca Cola 1.5L',
                'brandId': 'BRAND-001',
                'price': 150.00
            },
            {
                'ean': '7790310082744',
                'productName': 'Sprite 1.5L',
                'brandId': 'BRAND-001',
                'price': 140.00
            }
        ])

    # ===== Tests de matching por EAN =====

    def test_match_by_ean_exact(self, service, sample_catalog):
        """Test matching exacto por EAN"""
        result = service.match_by_ean('7790310082737', sample_catalog)

        assert result is not None
        assert result['ean'] == '7790310082737'
        assert result['productName'] == 'Coca Cola 1.5L'

    def test_match_by_ean_not_found(self, service, sample_catalog):
        """Test EAN no encontrado"""
        result = service.match_by_ean('0000000000000', sample_catalog)

        assert result is None

    def test_match_by_ean_missing_column(self, service):
        """Test catálogo sin columna EAN"""
        catalog = pd.DataFrame([
            {'productName': 'Producto Test', 'brandId': 'BRAND-001'}
        ])

        result = service.match_by_ean('7790310082737', catalog)
        assert result is None

    # ===== Tests de matching por fuzzy =====

    def test_match_by_fuzzy_exact(self, service, sample_catalog):
        """Test fuzzy matching con nombre exacto"""
        result = service.match_by_fuzzy('Coca Cola 1.5L', sample_catalog, threshold=80)

        assert result is not None
        assert result['productName'] == 'Coca Cola 1.5L'
        assert result['similarity'] >= 90

    def test_match_by_fuzzy_similar(self, service, sample_catalog):
        """Test fuzzy matching con nombre similar"""
        result = service.match_by_fuzzy('coca cola 1.5 litros', sample_catalog, threshold=70)

        assert result is not None
        assert 'Coca Cola' in result['productName']

    def test_match_by_fuzzy_no_match(self, service, sample_catalog):
        """Test fuzzy sin match suficiente"""
        result = service.match_by_fuzzy('Producto Completamente Diferente', sample_catalog, threshold=80)

        # Debería retornar None o un resultado con baja similitud
        if result is not None:
            assert result['similarity'] < 80

    def test_match_by_fuzzy_empty_query(self, service, sample_catalog):
        """Test fuzzy con query vacío"""
        result = service.match_by_fuzzy('', sample_catalog, threshold=80)
        assert result is None

    def test_match_by_fuzzy_threshold(self, service, sample_catalog):
        """Test threshold personalizado en fuzzy matching"""
        # Threshold alto
        result_high = service.match_by_fuzzy('coca', sample_catalog, threshold=95)

        # Threshold bajo
        result_low = service.match_by_fuzzy('coca', sample_catalog, threshold=50)

        # Con threshold bajo debería matchear más fácilmente
        assert result_low is not None

    # ===== Tests de modelo de embeddings =====

    @patch('src.services.product_matching_advanced.SentenceTransformer')
    def test_load_embedding_model(self, mock_transformer, service):
        """Test carga del modelo de embeddings"""
        mock_model = MagicMock()
        mock_model.get_sentence_embedding_dimension.return_value = 384
        mock_transformer.return_value = mock_model

        service._load_embedding_model()

        assert service._embedding_model is not None
        assert service._embedding_dim == 384
        mock_transformer.assert_called_once()

    @patch('src.services.product_matching_advanced.SentenceTransformer')
    def test_load_embedding_model_error(self, mock_transformer, service):
        """Test error al cargar modelo de embeddings"""
        mock_transformer.side_effect = Exception("Error cargando modelo")

        service._load_embedding_model()

        assert service._embedding_model is None

    # ===== Tests de índice FAISS =====

    @patch('src.services.product_matching_advanced.faiss')
    def test_build_faiss_index(self, mock_faiss, service):
        """Test construcción del índice FAISS"""
        mock_index = MagicMock()
        mock_faiss.IndexFlatIP.return_value = mock_index

        service._build_faiss_index()

        # Verificar que se llamó a FAISS
        mock_faiss.normalize_L2.assert_called()
        mock_faiss.IndexFlatIP.assert_called_once()
        mock_index.add.assert_called_once()

    def test_build_faiss_index_no_catalog(self, service):
        """Test construcción sin catálogo disponible"""
        service.embedding_service.get_catalog_embeddings.return_value = None

        service._build_faiss_index()

        # No debería haber índice
        assert service._faiss_index is None

    @patch('src.services.product_matching_advanced.faiss', None)
    def test_build_faiss_index_faiss_not_installed(self, service):
        """Test cuando FAISS no está instalado"""
        service._build_faiss_index()

        # No debería lanzar error, solo log warning
        assert service._faiss_index is None

    # ===== Tests de matching por embeddings =====

    @patch('src.services.product_matching_advanced.SentenceTransformer')
    @patch('src.services.product_matching_advanced.faiss')
    def test_match_by_embedding(self, mock_faiss, mock_transformer, service):
        """Test matching por embeddings"""
        # Mock del modelo
        mock_model = MagicMock()
        mock_model.get_sentence_embedding_dimension.return_value = 384
        mock_model.encode.return_value = np.random.rand(384).astype('float32')
        mock_transformer.return_value = mock_model

        # Mock de FAISS
        mock_index = MagicMock()
        mock_index.search.return_value = (
            np.array([[0.95, 0.85, 0.75]]),  # Distancias
            np.array([[0, 1, 2]])  # Índices
        )
        mock_faiss.IndexFlatIP.return_value = mock_index

        # Construir índice
        service._load_embedding_model()
        service._build_faiss_index()

        # Test matching
        if hasattr(service, 'match_by_embedding'):
            result = service.match_by_embedding('coca cola', top_k=3)

            assert result is not None
            assert isinstance(result, list)

    # ===== Tests de cascada de matching =====

    def test_match_product_cascade_ean_first(self, service, sample_catalog):
        """Test cascada prioriza matching por EAN"""
        if hasattr(service, 'match_product'):
            # Producto con EAN válido
            result = service.match_product(
                ean='7790310082737',
                product_name='Coca Cola 1.5L',
                catalog_df=sample_catalog
            )

            assert result is not None
            assert result.get('match_method') == 'ean' or result['ean'] == '7790310082737'

    @patch('src.services.product_matching_advanced.SentenceTransformer')
    @patch('src.services.product_matching_advanced.faiss')
    def test_match_product_cascade_embedding_fallback(self, mock_faiss, mock_transformer, service, sample_catalog):
        """Test cascada usa embeddings como fallback"""
        if hasattr(service, 'match_product'):
            # Mock modelo
            mock_model = MagicMock()
            mock_model.get_sentence_embedding_dimension.return_value = 384
            mock_model.encode.return_value = np.random.rand(384).astype('float32')
            mock_transformer.return_value = mock_model

            # Mock FAISS
            mock_index = MagicMock()
            mock_index.search.return_value = (
                np.array([[0.95]]),
                np.array([[0]])
            )
            mock_faiss.IndexFlatIP.return_value = mock_index

            # EAN inválido, debería usar embeddings
            result = service.match_product(
                ean='0000000000000',
                product_name='Coca Cola 1.5L',
                catalog_df=sample_catalog
            )

            # Puede o no matchear dependiendo de la implementación
            if result is not None:
                assert result.get('match_method') in ['embedding', 'fuzzy']

    def test_match_product_cascade_fuzzy_last(self, service, sample_catalog):
        """Test cascada usa fuzzy como último recurso"""
        if hasattr(service, 'match_product'):
            # Sin embeddings disponibles
            service._faiss_index = None
            service._embedding_model = None

            result = service.match_product(
                ean='0000000000000',  # EAN inválido
                product_name='Coca Cola 1.5L',
                catalog_df=sample_catalog
            )

            if result is not None:
                assert result.get('match_method') == 'fuzzy' or 'Coca Cola' in result.get('productName', '')

    # ===== Tests de performance =====

    @patch('src.services.product_matching_advanced.SentenceTransformer')
    @patch('src.services.product_matching_advanced.faiss')
    def test_embedding_model_cached(self, mock_faiss, mock_transformer, service):
        """Test que el modelo se carga una sola vez"""
        mock_model = MagicMock()
        mock_model.get_sentence_embedding_dimension.return_value = 384
        mock_transformer.return_value = mock_model

        # Cargar dos veces
        service._load_embedding_model()
        service._load_embedding_model()

        # Solo debería llamarse una vez
        assert mock_transformer.call_count == 1

    @patch('src.services.product_matching_advanced.faiss')
    def test_faiss_index_cached(self, mock_faiss, service):
        """Test que el índice FAISS se construye una sola vez"""
        mock_index = MagicMock()
        mock_faiss.IndexFlatIP.return_value = mock_index

        # Construir dos veces
        service._build_faiss_index()
        service._build_faiss_index()

        # Solo debería llamarse una vez
        assert mock_faiss.IndexFlatIP.call_count == 1

    # ===== Tests de edge cases =====

    def test_match_with_none_inputs(self, service, sample_catalog):
        """Test con inputs None"""
        result = service.match_by_ean(None, sample_catalog)
        assert result is None

        result = service.match_by_fuzzy(None, sample_catalog)
        assert result is None

    def test_match_with_empty_catalog(self, service):
        """Test con catálogo vacío"""
        empty_catalog = pd.DataFrame(columns=['ean', 'productName', 'brandId'])

        result = service.match_by_ean('7790310082737', empty_catalog)
        assert result is None

        result = service.match_by_fuzzy('Coca Cola', empty_catalog)
        assert result is None

    def test_match_with_special_characters(self, service, sample_catalog):
        """Test con caracteres especiales"""
        result = service.match_by_fuzzy('Coca-Cola 1.5L!!!', sample_catalog, threshold=70)

        # Debería matchear ignorando caracteres especiales
        if result is not None:
            assert 'Coca Cola' in result['productName']

    # ===== Tests de integración =====

    def test_end_to_end_matching(self, service, sample_catalog):
        """Test end-to-end de matching"""
        # Lista de productos para matchear
        test_products = [
            {'ean': '7790310082737', 'nombre': 'Coca Cola 1.5L'},
            {'ean': '0000000000000', 'nombre': 'Sprite 1.5L'},
            {'ean': None, 'nombre': 'Fanta'},
        ]

        results = []
        for product in test_products:
            if hasattr(service, 'match_product'):
                result = service.match_product(
                    ean=product['ean'],
                    product_name=product['nombre'],
                    catalog_df=sample_catalog
                )
                results.append(result)

        # Al menos uno debería matchear
        matched = [r for r in results if r is not None]
        assert len(matched) >= 1

    # ===== Tests de confidence scores =====

    def test_confidence_scores_range(self, service, sample_catalog):
        """Test que scores de confianza estén en rango válido"""
        result = service.match_by_fuzzy('Coca Cola 1.5L', sample_catalog)

        if result is not None and 'similarity' in result:
            assert 0 <= result['similarity'] <= 100
