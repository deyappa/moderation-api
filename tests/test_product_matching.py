"""
Tests para el servicio de matching de productos (básico)
"""
import pytest
import pandas as pd
from src.services.product_matching import ProductMatchingService


class TestProductMatching:
    """Tests para matching básico de productos"""

    @pytest.fixture
    def service(self):
        return ProductMatchingService(confidence_threshold=80)

    @pytest.fixture
    def sample_catalog(self):
        """Catálogo de muestra"""
        return pd.DataFrame([
            {
                'ean': '7790310082737',
                'name': 'Coca Cola 1.5L',
                'productName': 'Coca Cola 1.5L',
                'brandId': 'BRAND-001',
                'price': 150.00
            },
            {
                'ean': '7790310082744',
                'name': 'Sprite 1.5L',
                'productName': 'Sprite 1.5L',
                'brandId': 'BRAND-001',
                'price': 140.00
            },
            {
                'ean': '7790310082751',
                'name': 'Fanta 1.5L',
                'productName': 'Fanta 1.5L',
                'brandId': 'BRAND-001',
                'price': 140.00
            }
        ])

    @pytest.fixture
    def sample_eans(self):
        """EANs de muestra para matching"""
        return pd.DataFrame([
            {'ticketId': 'T1', 'ean': '7790310082737', 'nombre': 'Coca Cola'},
            {'ticketId': 'T2', 'ean': '7790310082744', 'nombre': 'Sprite'},
            {'ticketId': 'T3', 'ean': '9999999999999', 'nombre': 'Producto Desconocido'},
        ])

    # ===== Tests de matching por EAN =====

    def test_match_by_ean_exact_match(self, service, sample_eans, sample_catalog):
        """Test matching exacto por EAN"""
        result = service.match_by_ean(sample_eans, sample_catalog)

        assert len(result) == 3
        assert 'match_confidence' in result.columns
        assert 'match_method' in result.columns

        # Primeros dos deberían tener match
        matched = result[result['match_confidence'] >= service.confidence_threshold]
        assert len(matched) >= 2

    def test_match_by_ean_no_match(self, service, sample_catalog):
        """Test EAN sin match en catálogo"""
        eans_df = pd.DataFrame([
            {'ticketId': 'T1', 'ean': '0000000000000', 'nombre': 'Producto Inexistente'}
        ])

        result = service.match_by_ean(eans_df, sample_catalog)

        assert len(result) == 1
        # No debería haber match
        matched = result[result['match_confidence'] >= service.confidence_threshold]
        assert len(matched) == 0

    def test_match_by_ean_confidence(self, service, sample_eans, sample_catalog):
        """Test confianza de matching por EAN"""
        result = service.match_by_ean(sample_eans, sample_catalog)

        # Match exacto por EAN debería tener 100% confianza
        exact_matches = result[result['ean'].notna()]
        assert all(exact_matches['match_confidence'] == 100) or all(exact_matches['match_confidence'] == 0)

    def test_match_by_ean_method(self, service, sample_eans, sample_catalog):
        """Test método de matching registrado correctamente"""
        result = service.match_by_ean(sample_eans, sample_catalog)

        # Todos deberían tener match_method = 'ean' (cuando ambos DFs tienen columna ean)
        assert all(result['match_method'] == 'ean')

    # ===== Tests de matching por nombre =====

    def test_match_by_name_exact_match(self, service, sample_catalog):
        """Test matching exacto por nombre"""
        products_df = pd.DataFrame([
            {'ticketId': 'T1', 'nombre': 'Coca Cola 1.5L'}
        ])

        result = service.match_by_name(products_df, sample_catalog)

        assert len(result) >= 1
        # Debería encontrar match con alta confianza
        if len(result) > 0:
            assert result.iloc[0]['match_confidence'] >= 90

    def test_match_by_name_fuzzy_match(self, service, sample_catalog):
        """Test matching fuzzy (nombres similares)"""
        products_df = pd.DataFrame([
            {'ticketId': 'T1', 'nombre': 'coca cola 1,5l'},  # Variación
            {'ticketId': 'T2', 'nombre': 'Coca-Cola 1.5 Litros'}  # Otra variación
        ])

        result = service.match_by_name(products_df, sample_catalog)

        assert len(result) >= 1
        # Debería encontrar match aunque no sea exacto
        high_confidence = [r for r in result if r.get('match_confidence', 0) >= service.confidence_threshold]
        assert len(high_confidence) >= 1

    def test_match_by_name_no_match(self, service, sample_catalog):
        """Test sin match por nombre"""
        products_df = pd.DataFrame([
            {'ticketId': 'T1', 'nombre': 'Producto Totalmente Diferente XYZ'}
        ])

        result = service.match_by_name(products_df, sample_catalog)

        # Debería retornar resultado pero con baja confianza
        if len(result) > 0:
            assert result[0]['match_confidence'] < service.confidence_threshold

    def test_match_by_name_empty_name(self, service, sample_catalog):
        """Test con nombre vacío"""
        products_df = pd.DataFrame([
            {'ticketId': 'T1', 'nombre': ''},
            {'ticketId': 'T2', 'nombre': None}
        ])

        result = service.match_by_name(products_df, sample_catalog)

        # Nombres vacíos deberían ser ignorados
        assert len(result) == 0 or all(pd.isna(r.get('match_confidence')) for r in result)

    def test_match_by_name_custom_threshold(self, service, sample_catalog):
        """Test threshold personalizado para matching por nombre"""
        products_df = pd.DataFrame([
            {'ticketId': 'T1', 'nombre': 'Coca Cola 1.5L'}
        ])

        # Threshold muy alto (debería no matchear casi nada)
        result_high = service.match_by_name(products_df, sample_catalog, threshold=99)

        # Threshold muy bajo (debería matchear más)
        result_low = service.match_by_name(products_df, sample_catalog, threshold=50)

        # Con threshold bajo debería haber más o igual cantidad de matches
        assert len(result_low) >= len(result_high)

    # ===== Tests de case insensitivity =====

    def test_match_by_name_case_insensitive(self, service, sample_catalog):
        """Test que matching sea case-insensitive"""
        products_df = pd.DataFrame([
            {'ticketId': 'T1', 'nombre': 'COCA COLA 1.5L'},
            {'ticketId': 'T2', 'nombre': 'coca cola 1.5l'},
            {'ticketId': 'T3', 'nombre': 'CoCA CoLA 1.5L'}
        ])

        result = service.match_by_name(products_df, sample_catalog)

        # Todas deberían matchear con alta confianza
        high_confidence = [r for r in result if r.get('match_confidence', 0) >= 80]
        assert len(high_confidence) >= 2

    # ===== Tests de configuración =====

    def test_custom_confidence_threshold(self):
        """Test threshold de confianza personalizado"""
        service = ProductMatchingService(confidence_threshold=90)
        assert service.confidence_threshold == 90

    def test_default_confidence_threshold(self, service):
        """Test threshold de confianza por defecto"""
        assert service.confidence_threshold is not None
        assert isinstance(service.confidence_threshold, int)
        assert 0 <= service.confidence_threshold <= 100

    # ===== Tests de edge cases =====

    def test_empty_catalog(self, service, sample_eans):
        """Test con catálogo vacío"""
        empty_catalog = pd.DataFrame(columns=['ean', 'name', 'brandId'])
        result = service.match_by_ean(sample_eans, empty_catalog)

        # Debería retornar resultados sin matches
        assert len(result) == len(sample_eans)
        matched = result[result['match_confidence'] >= service.confidence_threshold]
        assert len(matched) == 0

    def test_empty_products(self, service, sample_catalog):
        """Test con productos vacíos"""
        empty_products = pd.DataFrame(columns=['ticketId', 'ean', 'nombre'])
        result = service.match_by_ean(empty_products, sample_catalog)

        assert len(result) == 0

    def test_match_with_missing_columns(self, service):
        """Test con columnas faltantes"""
        incomplete_eans = pd.DataFrame([
            {'ticketId': 'T1', 'ean': '7790310082737'}
            # Falta columna 'nombre'
        ])

        incomplete_catalog = pd.DataFrame([
            {'ean': '7790310082737'}
            # Falta columna 'name'
        ])

        # No debería lanzar error
        result = service.match_by_ean(incomplete_eans, incomplete_catalog)
        assert isinstance(result, pd.DataFrame)

    def test_match_catalog_without_ean_column(self, service, sample_eans):
        """Test matching con catálogo sin columna 'ean'"""
        catalog_without_ean = pd.DataFrame([
            {'name': 'Coca Cola 1.5L', 'brandId': 'BRAND-001'},
            {'name': 'Sprite 1.5L', 'brandId': 'BRAND-001'},
        ])

        result = service.match_by_ean(sample_eans, catalog_without_ean)

        # Debería retornar datos con match_confidence=0 y match_method='none'
        assert len(result) == len(sample_eans)
        assert 'match_confidence' in result.columns
        assert 'match_method' in result.columns
        assert all(result['match_confidence'] == 0)
        assert all(result['match_method'] == 'none')

    def test_match_eans_df_without_ean_column(self, service, sample_catalog):
        """Test matching con eans_df sin columna 'ean'"""
        eans_without_ean = pd.DataFrame([
            {'ticketId': 'T1', 'nombre': 'Coca Cola'},
            {'ticketId': 'T2', 'nombre': 'Sprite'},
        ])

        result = service.match_by_ean(eans_without_ean, sample_catalog)

        # Debería retornar datos con match_confidence=0 y match_method='none'
        assert len(result) == len(eans_without_ean)
        assert 'match_confidence' in result.columns
        assert 'match_method' in result.columns
        assert all(result['match_confidence'] == 0)
        assert all(result['match_method'] == 'none')

    # ===== Tests de performance =====

    def test_large_catalog_performance(self, service):
        """Test performance con catálogo grande"""
        import time

        # Crear catálogo grande
        large_catalog = pd.DataFrame([
            {
                'ean': f'77903100827{i:02d}',
                'name': f'Producto {i}',
                'brandId': 'BRAND-001'
            }
            for i in range(1000)
        ])

        eans = pd.DataFrame([
            {'ticketId': 'T1', 'ean': '7790310082737', 'nombre': 'Producto Test'}
        ])

        start = time.time()
        result = service.match_by_ean(eans, large_catalog)
        elapsed = time.time() - start

        # Debería completar en tiempo razonable (< 1 segundo)
        assert elapsed < 1.0
        assert len(result) == 1
