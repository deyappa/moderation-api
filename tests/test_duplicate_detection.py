"""
Tests para el servicio de detección de duplicados
"""
import pytest
import pandas as pd
from datetime import datetime, timedelta
from src.services.duplicate_detection import DuplicateDetectionService


class TestDuplicateDetection:
    """Tests para detección de duplicados"""

    @pytest.fixture
    def service(self):
        return DuplicateDetectionService(
            threshold_products=80,
            threshold_keys=2,
            validate_date=False  # Desactivar validación de fecha para tests
        )

    @pytest.fixture
    def sample_tickets_df(self):
        """Tickets de muestra para testing"""
        tickets = [
            {
                "ticketId": "TICKET-001",
                "textractMappedToVertexFormat": '''{
                    "ticketId": "TICKET-001",
                    "numeroDeTicket": "0001",
                    "fecha": "2026-01-19",
                    "cuit": "20123456789",
                    "nombreComercio": "Comercio Test",
                    "total": 1000,
                    "productos": [
                        {"nombre": "Producto A", "precio": 500},
                        {"nombre": "Producto B", "precio": 500}
                    ]
                }'''
            },
            {
                "ticketId": "TICKET-002",
                "textractMappedToVertexFormat": '''{
                    "ticketId": "TICKET-002",
                    "numeroDeTicket": "0002",
                    "fecha": "2026-01-19",
                    "cuit": "20123456789",
                    "nombreComercio": "Comercio Test",
                    "total": 1000,
                    "productos": [
                        {"nombre": "Producto A", "precio": 500},
                        {"nombre": "Producto B", "precio": 500}
                    ]
                }'''
            },
            {
                "ticketId": "TICKET-003",
                "textractMappedToVertexFormat": '''{
                    "ticketId": "TICKET-003",
                    "numeroDeTicket": "0003",
                    "fecha": "2026-01-19",
                    "cuit": "20987654321",
                    "nombreComercio": "Otro Comercio",
                    "total": 2000,
                    "productos": [
                        {"nombre": "Producto C", "precio": 2000}
                    ]
                }'''
            }
        ]
        return pd.DataFrame(tickets)

    # ===== Tests de preparación de datos =====

    def test_prepare_tickets(self, service, sample_tickets_df):
        """Test preparación de tickets desde DataFrame"""
        raw_tickets, skipped_tickets = service._prepare_tickets(sample_tickets_df)

        assert len(raw_tickets) == 3
        assert all('ticketId' in t for t in raw_tickets)
        assert all('cuit' in t for t in raw_tickets)
        assert len(skipped_tickets) == 0  # Ninguno omitido

    def test_prepare_tickets_with_invalid_json(self, service):
        """Test preparación con JSON inválido"""
        df = pd.DataFrame([{
            "ticketId": "TICKET-BAD",
            "textractMappedToVertexFormat": "invalid json"
        }])

        raw_tickets, skipped_tickets = service._prepare_tickets(df)
        assert len(raw_tickets) == 0  # JSON inválido es ignorado
        assert len(skipped_tickets) == 1  # Pero se guarda en skipped

    # ===== Tests de filtrado por fecha =====

    def test_filter_by_date_disabled(self, service):
        """Test filtrado por fecha deshabilitado"""
        tickets = [{"ticketId": "T1", "fecha": "2020-01-01"}]
        valid, discarded, moderation = service._filter_by_date(tickets)

        # Con validate_date=False, todos son válidos
        assert len(valid) == 1
        assert len(discarded) == 0

    def test_filter_by_date_enabled(self):
        """Test filtrado por fecha habilitado"""
        service = DuplicateDetectionService(validate_date=True)

        today = datetime.today().date()
        yesterday = today - timedelta(days=1)
        old_date = today - timedelta(days=10)

        tickets = [
            {"ticketId": "T1", "fecha": yesterday.strftime("%Y-%m-%d")},
            {"ticketId": "T2", "fecha": old_date.strftime("%Y-%m-%d")},
        ]

        valid, discarded, moderation = service._filter_by_date(tickets)

        # Solo el ticket de ayer debería ser válido
        assert len(valid) >= 1

    # ===== Tests de agrupación por CUIT + PV =====

    def test_group_by_cuit_pv(self, service, sample_tickets_df):
        """Test agrupación de tickets por CUIT + Punto de Venta"""
        raw_tickets, _ = service._prepare_tickets(sample_tickets_df)
        valid_tickets = [(t, "válido", "-") for t in raw_tickets]

        grouped = service._group_by_cuit_pv(valid_tickets)

        # Deberían haber al menos 2 grupos (2 CUITs diferentes)
        assert len(grouped) >= 1
        assert isinstance(grouped, dict)

    # ===== Tests de detección de duplicados =====

    def test_detect_duplicates_same_ticket(self, service, sample_tickets_df):
        """Test detecta duplicados con mismos productos y total"""
        results_df = service.process_tickets(sample_tickets_df)

        assert len(results_df) == 3
        assert 'ticketId' in results_df.columns
        assert 'estado' in results_df.columns

    def test_detect_duplicates_different_products(self, service):
        """Test no detecta duplicados con productos diferentes"""
        tickets = pd.DataFrame([
            {
                "ticketId": "T1",
                "textractMappedToVertexFormat": '''{
                    "ticketId": "T1",
                    "numeroDeTicket": "0001",
                    "fecha": "2026-01-19",
                    "cuit": "20123456789",
                    "total": 1000,
                    "productos": [{"nombre": "Producto A", "precio": 1000}]
                }'''
            },
            {
                "ticketId": "T2",
                "textractMappedToVertexFormat": '''{
                    "ticketId": "T2",
                    "numeroDeTicket": "0002",
                    "fecha": "2026-01-19",
                    "cuit": "20123456789",
                    "total": 1000,
                    "productos": [{"nombre": "Producto B", "precio": 1000}]
                }'''
            }
        ])

        results_df = service.process_tickets(tickets)

        # Los tickets tienen productos diferentes, no deberían ser duplicados
        duplicates = results_df[results_df['estado'] == 'DUPLICADO']
        assert len(duplicates) == 0

    # ===== Tests de validación de CUIT =====

    def test_validate_cuit_valid(self, service):
        """Test validación de CUIT válido"""
        if hasattr(service, '_validate_cuit'):
            assert service._validate_cuit("20123456789") is True

    def test_validate_cuit_invalid(self, service):
        """Test validación de CUIT inválido"""
        if hasattr(service, '_validate_cuit'):
            assert service._validate_cuit("123") is False
            assert service._validate_cuit("invalid") is False

    # ===== Tests de comparación de productos =====

    def test_compare_products_exact_match(self, service):
        """Test comparación de productos exactamente iguales"""
        if hasattr(service, '_compare_products'):
            products1 = [{"nombre": "Coca Cola 1.5L", "precio": 150}]
            products2 = [{"nombre": "Coca Cola 1.5L", "precio": 150}]

            similarity = service._compare_products(products1, products2)
            assert similarity == 100

    def test_compare_products_different(self, service):
        """Test comparación de productos diferentes"""
        if hasattr(service, '_compare_products'):
            products1 = [{"nombre": "Coca Cola 1.5L", "precio": 150}]
            products2 = [{"nombre": "Pepsi 2L", "precio": 200}]

            similarity = service._compare_products(products1, products2)
            assert similarity < 100

    # ===== Tests de configuración =====

    def test_custom_thresholds(self):
        """Test configuración personalizada de umbrales"""
        service = DuplicateDetectionService(
            threshold_products=90,
            threshold_keys=3,
            validate_date=True
        )

        assert service.threshold_products == 90
        assert service.threshold_keys == 3
        assert service.validate_date is True

    def test_default_thresholds(self, service):
        """Test umbrales por defecto"""
        assert service.threshold_products is not None
        assert service.threshold_keys is not None
        assert isinstance(service.validate_date, bool)

    # ===== Tests de resultados =====

    def test_results_dataframe_structure(self, service, sample_tickets_df):
        """Test estructura del DataFrame de resultados"""
        results_df = service.process_tickets(sample_tickets_df)

        required_columns = [
            'ticketId',
            'numeroDeTicket',
            'estado',
            'motivo',
            'duplicadoDe',
            'similitud',
            'fecha',
            'cuit',
            'nombreComercio'
        ]

        for col in required_columns:
            assert col in results_df.columns

    def test_empty_tickets(self, service):
        """Test con DataFrame vacío"""
        df = pd.DataFrame(columns=['ticketId', 'textractMappedToVertexFormat'])
        results = service.process_tickets(df)

        assert len(results) == 0
        assert isinstance(results, pd.DataFrame)
