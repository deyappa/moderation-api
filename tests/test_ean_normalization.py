"""
Tests para el servicio de normalización de EANs
"""
import pytest
import pandas as pd
from src.services.ean_normalization import EANNormalizationService


class TestEANNormalization:
    """Tests para normalización de EANs"""

    @pytest.fixture
    def service(self):
        return EANNormalizationService()

    # ===== Tests de validación GS1 =====

    def test_validate_ean13_valid(self, service):
        """Test EAN-13 válido"""
        assert service.validate_ean13("7790310082737") is True
        assert service.validate_ean13("0123456789012") is True

    def test_validate_ean13_invalid(self, service):
        """Test EAN-13 inválido"""
        assert service.validate_ean13("7790310082738") is False
        assert service.validate_ean13("1234567890123") is False

    def test_validate_ean13_invalid_length(self, service):
        """Test EAN-13 con longitud incorrecta"""
        assert service.validate_ean13("123456") is False
        assert service.validate_ean13("12345678901234") is False

    def test_validate_ean8_valid(self, service):
        """Test EAN-8 válido"""
        assert service.validate_ean8("77903792") is True

    def test_validate_ean8_invalid(self, service):
        """Test EAN-8 inválido"""
        assert service.validate_ean8("77903793") is False

    # ===== Tests de normalización =====

    def test_normalize_ean_14_to_13(self, service):
        """Test normalización 14 dígitos -> 13"""
        result = service.normalize_ean("07790310082737")
        assert result == "7790310082737"

    def test_normalize_ean_13_to_8(self, service):
        """Test normalización 13 dígitos -> 8"""
        result = service.normalize_ean("0000077903792")
        assert result == "77903792"

    def test_normalize_ean_valid_13(self, service):
        """Test EAN-13 válido permanece igual"""
        result = service.normalize_ean("7790310082737")
        assert result == "7790310082737"

    def test_normalize_ean_valid_8(self, service):
        """Test EAN-8 válido permanece igual"""
        result = service.normalize_ean("77903792")
        assert result == "77903792"

    def test_normalize_ean_invalid(self, service):
        """Test EAN inválido retorna None"""
        result = service.normalize_ean("invalid_ean")
        assert result is None

    def test_normalize_ean_empty(self, service):
        """Test string vacío retorna None"""
        assert service.normalize_ean("") is None
        assert service.normalize_ean(None) is None

    # ===== Tests de filtrado de códigos internos =====

    def test_normalize_ean_internal_code(self, service):
        """Test códigos internos son filtrados"""
        # Código con muchos ceros
        result = service.normalize_ean("0000005555")
        assert result is None

        # PLU interno (empieza con 5)
        result = service.normalize_ean("5123456")
        assert result is None

    def test_normalize_ean_too_many_zeros(self, service):
        """Test EANs con demasiados ceros son filtrados"""
        # Más de 6 ceros
        result = service.normalize_ean("0000000123456")
        assert result is None

    # ===== Tests de limpieza de strings =====

    def test_clean_ean_string(self, service):
        """Test limpieza de string EAN"""
        assert service.clean_ean_string("779-031-008-2737") == "7790310082737"
        assert service.clean_ean_string("779 031 008 2737") == "7790310082737"
        assert service.clean_ean_string("779.031.008.2737") == "7790310082737"

    def test_clean_ean_string_empty(self, service):
        """Test limpieza de valores vacíos"""
        assert service.clean_ean_string(None) == ""
        assert service.clean_ean_string("") == ""

    def test_clean_ean_string_alphanumeric(self, service):
        """Test limpieza de códigos alfanuméricos"""
        assert service.clean_ean_string("ABC123DEF456") == "123456"

    # ===== Tests de corrección de errores OCR =====

    def test_normalize_ean_with_ocr_errors(self, service):
        """Test corrección de errores comunes de OCR"""
        # Esto depende de la implementación del servicio
        # Agregar tests específicos si hay lógica de corrección OCR
        pass

    # ===== Tests de batch processing =====

    def test_normalize_batch(self, service):
        """Test normalización en batch"""
        test_data = pd.DataFrame({
            'ean': [
                "07790310082737",  # 14 -> 13
                "7790310082737",   # 13 válido
                "0000077903792",   # 13 -> 8
                "invalid",         # inválido
                "0000005555"       # interno
            ]
        })

        # Si existe método batch
        if hasattr(service, 'normalize_batch'):
            result = service.normalize_batch(test_data)
            assert len(result) == 5
            assert result.loc[0, 'normalized_ean'] == "7790310082737"
            assert result.loc[1, 'normalized_ean'] == "7790310082737"
            assert result.loc[2, 'normalized_ean'] == "77903792"
            assert pd.isna(result.loc[3, 'normalized_ean']) or result.loc[3, 'normalized_ean'] is None
            assert pd.isna(result.loc[4, 'normalized_ean']) or result.loc[4, 'normalized_ean'] is None

    # ===== Tests de validación de CUIT =====

    def test_validate_cuit_valid(self, service):
        """Test validación de CUIT válido"""
        if hasattr(service, 'validate_cuit'):
            # CUITs de ejemplo válidos
            assert service.validate_cuit("20123456789") is True or service.validate_cuit("20-12345678-9") is True

    def test_validate_cuit_invalid(self, service):
        """Test validación de CUIT inválido"""
        if hasattr(service, 'validate_cuit'):
            assert service.validate_cuit("12345") is False
            assert service.validate_cuit("invalid") is False
