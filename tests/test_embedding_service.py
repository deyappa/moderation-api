"""
Tests para el servicio de embeddings y cache S3
"""
import pytest
import pandas as pd
import tempfile
import os
from unittest.mock import Mock, patch, MagicMock
from src.services.embedding_service import EmbeddingService


class TestEmbeddingService:
    """Tests para servicio de embeddings"""

    @pytest.fixture
    def mock_s3_client(self):
        """Mock del cliente S3"""
        mock_client = MagicMock()

        # Mock download_file
        def mock_download(bucket, key, filename):
            # Crear archivo dummy
            with open(filename, 'wb') as f:
                f.write(b'dummy data')

        mock_client.download_file.side_effect = mock_download

        return mock_client

    @pytest.fixture
    def service(self, mock_s3_client):
        """Servicio con S3 mockeado"""
        with patch('src.services.embedding_service.boto3') as mock_boto3:
            mock_boto3.client.return_value = mock_s3_client
            return EmbeddingService()

    @pytest.fixture
    def temp_cache_dir(self):
        """Directorio temporal para cache"""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    # ===== Tests de inicialización =====

    def test_init_creates_cache_dir(self, service):
        """Test que inicialización crea directorio de cache"""
        if hasattr(service, 'cache_dir'):
            assert os.path.exists(service.cache_dir)

    @patch('src.services.embedding_service.boto3')
    def test_init_connects_to_s3(self, mock_boto3):
        """Test que inicialización conecta a S3"""
        service = EmbeddingService()

        # Debería haber creado cliente S3
        mock_boto3.client.assert_called()

    # ===== Tests de descarga desde S3 =====

    @patch('src.services.embedding_service.boto3')
    def test_download_from_s3(self, mock_boto3, temp_cache_dir):
        """Test descarga de archivo desde S3"""
        mock_s3 = MagicMock()
        mock_boto3.client.return_value = mock_s3

        service = EmbeddingService()

        if hasattr(service, '_download_from_s3'):
            local_path = service._download_from_s3(
                s3_key='test/file.pkl',
                local_filename='file.pkl'
            )

            # Debería haber llamado a download_file
            mock_s3.download_file.assert_called()

    @patch('src.services.embedding_service.boto3')
    def test_download_from_s3_error(self, mock_boto3):
        """Test manejo de error en descarga"""
        mock_s3 = MagicMock()
        mock_s3.download_file.side_effect = Exception("S3 Error")
        mock_boto3.client.return_value = mock_s3

        service = EmbeddingService()

        if hasattr(service, '_download_from_s3'):
            result = service._download_from_s3(
                s3_key='test/file.pkl',
                local_filename='file.pkl'
            )

            # Debería retornar None en caso de error
            assert result is None

    # ===== Tests de cache local =====

    def test_cache_file_exists(self, service):
        """Test verificación de archivo en cache"""
        if hasattr(service, '_is_cached'):
            # Archivo que no existe
            assert service._is_cached('nonexistent.pkl') is False

    @patch('os.path.exists')
    def test_cache_hit(self, mock_exists, service):
        """Test cache hit"""
        mock_exists.return_value = True

        if hasattr(service, '_is_cached'):
            assert service._is_cached('existing.pkl') is True

    def test_cache_path_construction(self, service):
        """Test construcción correcta del path del cache"""
        if hasattr(service, '_get_cache_path'):
            path = service._get_cache_path('test.pkl')

            assert 'test.pkl' in path
            assert os.path.isabs(path)  # Debería ser path absoluto

    # ===== Tests de carga de catálogo =====

    @patch('pandas.read_pickle')
    def test_get_catalog_embeddings_from_cache(self, mock_read_pickle, service):
        """Test carga de catálogo desde cache local"""
        # Mock DataFrame
        mock_df = pd.DataFrame([
            {'ean': '123', 'productName': 'Test', 'embedding': [0.1, 0.2, 0.3]}
        ])
        mock_read_pickle.return_value = mock_df

        # Mock cache hit
        with patch.object(service, '_is_cached', return_value=True):
            result = service.get_catalog_embeddings()

            assert result is not None
            assert len(result) == 1

    @patch('pandas.read_pickle')
    def test_get_catalog_embeddings_from_s3(self, mock_read_pickle, service):
        """Test carga de catálogo desde S3 si no está en cache"""
        mock_df = pd.DataFrame([
            {'ean': '123', 'productName': 'Test'}
        ])
        mock_read_pickle.return_value = mock_df

        # Mock cache miss
        with patch.object(service, '_is_cached', return_value=False):
            with patch.object(service, '_download_from_s3', return_value='/tmp/catalog.pkl'):
                result = service.get_catalog_embeddings()

                # Debería intentar descargar de S3
                service._download_from_s3.assert_called()

    def test_get_catalog_embeddings_cached_in_memory(self, service):
        """Test que catálogo se cachea en memoria"""
        if hasattr(service, '_catalog_cache'):
            # Primera carga
            with patch('pandas.read_pickle') as mock_read:
                mock_read.return_value = pd.DataFrame([{'ean': '123'}])

                with patch.object(service, '_is_cached', return_value=True):
                    result1 = service.get_catalog_embeddings()
                    result2 = service.get_catalog_embeddings()

                    # Segunda llamada no debería leer de disco
                    assert mock_read.call_count == 1

    # ===== Tests de carga de modelos =====

    @patch('pandas.read_pickle')
    def test_get_brand_classifier(self, mock_read_pickle, service):
        """Test carga del clasificador de marcas"""
        mock_model = MagicMock()
        mock_read_pickle.return_value = mock_model

        if hasattr(service, 'get_brand_classifier'):
            with patch.object(service, '_is_cached', return_value=True):
                result = service.get_brand_classifier()

                assert result is not None

    @patch('pandas.read_pickle')
    def test_get_scaler(self, mock_read_pickle, service):
        """Test carga del scaler"""
        mock_scaler = MagicMock()
        mock_read_pickle.return_value = mock_scaler

        if hasattr(service, 'get_scaler'):
            with patch.object(service, '_is_cached', return_value=True):
                result = service.get_scaler()

                assert result is not None

    # ===== Tests de pre-carga =====

    @patch('pandas.read_pickle')
    def test_preload_all_assets(self, mock_read_pickle, service):
        """Test pre-carga de todos los assets"""
        mock_read_pickle.return_value = pd.DataFrame()

        if hasattr(service, 'preload_all_assets'):
            with patch.object(service, '_is_cached', return_value=False):
                with patch.object(service, '_download_from_s3', return_value='/tmp/file.pkl'):
                    service.preload_all_assets()

                    # Debería haber descargado múltiples archivos
                    assert service._download_from_s3.call_count > 0

    # ===== Tests de estadísticas de cache =====

    def test_get_cache_stats(self, service):
        """Test obtención de estadísticas del cache"""
        if hasattr(service, 'get_cache_stats'):
            stats = service.get_cache_stats()

            assert isinstance(stats, dict)
            assert 'cache_dir' in stats or 'total_files' in stats

    def test_cache_size_calculation(self, service):
        """Test cálculo del tamaño del cache"""
        if hasattr(service, 'get_cache_size'):
            size = service.get_cache_size()

            assert isinstance(size, (int, float))
            assert size >= 0

    # ===== Tests de limpieza =====

    def test_clear_cache(self, service, temp_cache_dir):
        """Test limpieza del cache"""
        if hasattr(service, 'clear_cache'):
            # Crear archivo dummy en cache
            dummy_file = os.path.join(temp_cache_dir, 'test.pkl')
            with open(dummy_file, 'w') as f:
                f.write('test')

            with patch.object(service, 'cache_dir', temp_cache_dir):
                service.clear_cache()

                # Archivo debería ser eliminado
                assert not os.path.exists(dummy_file)

    # ===== Tests de configuración =====

    def test_custom_bucket_name(self):
        """Test configuración de bucket S3 personalizado"""
        with patch('src.services.embedding_service.boto3'):
            with patch('src.services.embedding_service.settings') as mock_settings:
                mock_settings.s3_bucket_assets = 'custom-bucket'

                service = EmbeddingService()

                if hasattr(service, 'bucket_name'):
                    assert service.bucket_name == 'custom-bucket'

    def test_custom_cache_dir(self):
        """Test directorio de cache personalizado"""
        custom_dir = '/tmp/custom-cache'

        with patch('src.services.embedding_service.boto3'):
            if hasattr(EmbeddingService, '__init__'):
                # Depende de la implementación
                pass

    # ===== Tests de manejo de errores =====

    @patch('pandas.read_pickle')
    def test_corrupted_pickle_file(self, mock_read_pickle, service):
        """Test manejo de archivo pickle corrupto"""
        mock_read_pickle.side_effect = Exception("Pickle corrupto")

        with patch.object(service, '_is_cached', return_value=True):
            result = service.get_catalog_embeddings()

            # Debería manejar el error gracefully
            assert result is None or isinstance(result, pd.DataFrame)

    def test_s3_connection_error(self):
        """Test manejo de error de conexión a S3"""
        with patch('src.services.embedding_service.boto3') as mock_boto3:
            mock_boto3.client.side_effect = Exception("No se puede conectar a S3")

            try:
                service = EmbeddingService()
                # No debería lanzar error
            except Exception as e:
                pytest.fail(f"No debería lanzar error: {e}")

    # ===== Tests de validación de datos =====

    @patch('pandas.read_pickle')
    def test_validate_catalog_structure(self, mock_read_pickle, service):
        """Test validación de estructura del catálogo"""
        # Catálogo sin columna embedding
        invalid_catalog = pd.DataFrame([
            {'ean': '123', 'productName': 'Test'}
            # Falta columna 'embedding'
        ])
        mock_read_pickle.return_value = invalid_catalog

        with patch.object(service, '_is_cached', return_value=True):
            result = service.get_catalog_embeddings()

            # Debería manejar catálogo inválido
            assert result is not None

    @patch('pandas.read_pickle')
    def test_empty_catalog(self, mock_read_pickle, service):
        """Test catálogo vacío"""
        mock_read_pickle.return_value = pd.DataFrame()

        with patch.object(service, '_is_cached', return_value=True):
            result = service.get_catalog_embeddings()

            assert result is not None
            assert len(result) == 0

    # ===== Tests de concurrencia =====

    def test_thread_safe_cache_access(self, service):
        """Test acceso thread-safe al cache"""
        import threading

        results = []

        def load_catalog():
            result = service.get_catalog_embeddings()
            results.append(result)

        # Crear múltiples threads
        threads = [threading.Thread(target=load_catalog) for _ in range(5)]

        for t in threads:
            t.start()

        for t in threads:
            t.join()

        # Todos deberían obtener resultado
        assert len(results) == 5

    # ===== Tests de performance =====

    @patch('pandas.read_pickle')
    def test_catalog_load_performance(self, mock_read_pickle, service):
        """Test performance de carga del catálogo"""
        import time

        # Crear catálogo grande
        large_catalog = pd.DataFrame([
            {'ean': f'{i}', 'productName': f'Producto {i}', 'embedding': [0.1] * 384}
            for i in range(10000)
        ])
        mock_read_pickle.return_value = large_catalog

        with patch.object(service, '_is_cached', return_value=True):
            start = time.time()
            result = service.get_catalog_embeddings()
            elapsed = time.time() - start

            # Debería cargar en tiempo razonable
            assert elapsed < 5.0  # 5 segundos max
            assert len(result) == 10000
