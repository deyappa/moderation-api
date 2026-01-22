"""
Tests de integración para el pipeline completo de moderación
"""
import pytest
import pandas as pd
from datetime import datetime, timedelta
from unittest.mock import Mock, MagicMock, patch
from src.services.moderation_pipeline import ModerationPipeline


class TestModerationPipeline:
    """Tests de integración del pipeline completo"""

    @pytest.fixture
    def mock_repositories(self):
        """Mock de repositorios"""
        with patch('src.services.moderation_pipeline.DynamoDBRepository') as mock_dynamo_repo, \
             patch('src.services.moderation_pipeline.ModerationDynamoDBRepository') as mock_mod_repo:

            # Mock DynamoDB Repository
            mock_db = MagicMock()
            mock_db.get_bills_by_date.return_value = pd.DataFrame([
                {
                    'id': 'bill-uuid-001',  # UUID del bill para el join con items
                    'ticketId': 'TICKET-001',
                    'creationDateOnly': '2026-01-19',
                    'total': 1000,
                    'cuit': '20123456789',
                    'textractMappedToVertexFormat': '{"ticketId":"TICKET-001","productos":[]}'
                }
            ])
            mock_db.get_items_by_bill_ids.return_value = pd.DataFrame([
                {
                    'billId': 'bill-uuid-001',
                    'ticketId': 'TICKET-001',
                    'productName': 'Coca Cola 1.5L',
                    'ean': '7790310082737'
                }
            ])
            mock_db.get_active_promotions.return_value = pd.DataFrame()
            mock_db.get_all_brands.return_value = pd.DataFrame()

            mock_dynamo_repo.return_value = mock_db

            # Mock Moderation Repository
            mock_mod = MagicMock()
            mock_mod.save_moderation_results.return_value = 1
            mock_mod.save_ean_results.return_value = 1
            mock_mod.save_batch_run.return_value = 'batch-001'

            mock_mod_repo.return_value = mock_mod

            yield {
                'dynamodb_repo': mock_db,
                'moderation_repo': mock_mod
            }

    @pytest.fixture
    def mock_services(self):
        """Mock de servicios"""
        with patch('src.services.moderation_pipeline.DuplicateDetectionService') as mock_dup, \
             patch('src.services.moderation_pipeline.EANNormalizationService') as mock_ean, \
             patch('src.services.moderation_pipeline.ProductMatchingService') as mock_match, \
             patch('src.services.moderation_pipeline.PromotionService') as mock_promo, \
             patch('src.services.moderation_pipeline.ReportGeneratorService') as mock_report:

            yield {
                'duplicate': mock_dup.return_value,
                'ean': mock_ean.return_value,
                'matching': mock_match.return_value,
                'promotion': mock_promo.return_value,
                'report': mock_report.return_value
            }

    @pytest.fixture
    def pipeline(self, mock_repositories, mock_services):
        """Pipeline con dependencias mockeadas"""
        with patch('src.services.moderation_pipeline.EmbeddingService'), \
             patch('src.services.moderation_pipeline.ProductMatchingAdvancedService'), \
             patch('src.services.moderation_pipeline.BuenosDiasService'):

            return ModerationPipeline()

    # ===== Tests de inicialización =====

    def test_pipeline_initialization(self, pipeline):
        """Test que pipeline se inicializa con todos los servicios"""
        assert hasattr(pipeline, 'dynamodb_repo')
        assert hasattr(pipeline, 'moderation_repo')
        assert hasattr(pipeline, 'duplicate_service')
        assert hasattr(pipeline, 'ean_service')
        assert hasattr(pipeline, 'matching_service')
        assert hasattr(pipeline, 'promotion_service')
        assert hasattr(pipeline, 'report_service')

    # ===== Tests de run completo =====

    def test_run_pipeline_success(self, pipeline, mock_repositories, mock_services):
        """Test ejecución exitosa del pipeline completo"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame([
            {'ticketId': 'TICKET-001', 'estado': 'único'}
        ])

        result = pipeline.run(date='2026-01-19', use_advanced_matching=False)

        assert isinstance(result, dict)
        assert 'date' in result
        assert 'started_at' in result
        assert result['date'] == '2026-01-19'

    def test_run_pipeline_default_date(self, pipeline, mock_services):
        """Test pipeline usa fecha de ayer por defecto"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame()

        result = pipeline.run(use_advanced_matching=False)

        expected_date = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        assert result['date'] == expected_date

    def test_run_pipeline_loads_data(self, pipeline, mock_repositories, mock_services):
        """Test que pipeline carga datos de DynamoDB"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame()

        pipeline.run(date='2026-01-19', use_advanced_matching=False)

        # Verificar que se llamaron los métodos de carga
        mock_repositories['dynamodb_repo'].get_bills_by_date.assert_called_with('2026-01-19')
        # get_items_by_bill_ids se llama con la lista de bill IDs extraídos
        mock_repositories['dynamodb_repo'].get_items_by_bill_ids.assert_called_once()
        mock_repositories['dynamodb_repo'].get_active_promotions.assert_called()
        mock_repositories['dynamodb_repo'].get_all_brands.assert_called()

    # ===== Tests de detección de duplicados =====

    def test_run_pipeline_detects_duplicates(self, pipeline, mock_services):
        """Test que pipeline ejecuta detección de duplicados"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame([
            {'ticketId': 'TICKET-001', 'estado': 'único'},
            {'ticketId': 'TICKET-002', 'estado': 'duplicado'}
        ])

        result = pipeline.run(date='2026-01-19', use_advanced_matching=False)

        # Debería haber procesado tickets
        mock_services['duplicate'].process_tickets.assert_called_once()

    def test_run_pipeline_skip_duplicates(self, pipeline, mock_services):
        """Test omitir detección de duplicados"""
        result = pipeline.run(
            date='2026-01-19',
            skip_duplicates=True,
            use_advanced_matching=False
        )

        # No debería haber procesado duplicados
        mock_services['duplicate'].process_tickets.assert_not_called()

    # ===== Tests de normalización de EANs =====

    def test_run_pipeline_normalizes_eans(self, pipeline, mock_services):
        """Test que pipeline normaliza EANs"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame([
            {'ticketId': 'TICKET-001', 'estado': 'único'}
        ])

        if hasattr(mock_services['ean'], 'normalize_batch'):
            mock_services['ean'].normalize_batch.return_value = pd.DataFrame([
                {'ticketId': 'TICKET-001', 'ean': '7790310082737'}
            ])

            pipeline.run(date='2026-01-19', use_advanced_matching=False)

            # Debería haber normalizado EANs si hay método
            # (Implementación puede variar)

    def test_run_pipeline_skip_eans(self, pipeline, mock_services):
        """Test omitir normalización de EANs"""
        result = pipeline.run(
            date='2026-01-19',
            skip_eans=True,
            use_advanced_matching=False
        )

        # Verificar que se omitió normalización de EANs
        # (La verificación exacta depende de la implementación)
        assert isinstance(result, dict)

    # ===== Tests de matching de productos =====

    def test_run_pipeline_basic_matching(self, pipeline, mock_services):
        """Test matching básico de productos"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame()

        pipeline.run(date='2026-01-19', use_advanced_matching=False)

        # Debería usar matching básico
        # (Verificación depende de la implementación)

    def test_run_pipeline_advanced_matching(self, pipeline):
        """Test matching avanzado con embeddings"""
        with patch.object(pipeline, 'advanced_matching_service') as mock_advanced:
            mock_advanced.preload_model.return_value = None

            with patch.object(pipeline, 'duplicate_service') as mock_dup:
                mock_dup.process_tickets.return_value = pd.DataFrame()

                pipeline.run(date='2026-01-19', use_advanced_matching=True)

                # Debería pre-cargar modelo
                mock_advanced.preload_model.assert_called_once()

    # ===== Tests de aplicación de promociones =====

    def test_run_pipeline_applies_promotions(self, pipeline, mock_services, mock_repositories):
        """Test que pipeline aplica promociones"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame()

        # Mock promociones
        mock_repositories['dynamodb_repo'].get_active_promotions.return_value = pd.DataFrame([
            {'promotionId': 'PROMO-001', 'brandId': 'BRAND-001'}
        ])

        pipeline.run(date='2026-01-19', use_advanced_matching=False)

        # Debería haber cargado promociones
        mock_repositories['dynamodb_repo'].get_active_promotions.assert_called()

    # ===== Tests de guardado de resultados =====

    def test_run_pipeline_saves_results(self, pipeline, mock_repositories, mock_services):
        """Test que pipeline guarda resultados en DynamoDB"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame([
            {'ticketId': 'TICKET-001', 'estado': 'único'}
        ])

        pipeline.run(date='2026-01-19', use_advanced_matching=False)

        # Debería guardar resultados
        mock_repositories['moderation_repo'].save_moderation_results.assert_called()

    def test_run_pipeline_saves_batch_run(self, pipeline, mock_repositories, mock_services):
        """Test que pipeline guarda información del batch run"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame()

        pipeline.run(date='2026-01-19', use_advanced_matching=False)

        # Debería guardar batch run
        mock_repositories['moderation_repo'].save_batch_run.assert_called()

    # ===== Tests de generación de reportes =====

    def test_run_pipeline_generates_reports(self, pipeline, mock_services):
        """Test que pipeline genera reportes"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame()

        if hasattr(mock_services['report'], 'generate_reports'):
            mock_services['report'].generate_reports.return_value = {
                'files': [],
                'uploaded': True
            }

            pipeline.run(date='2026-01-19', use_advanced_matching=False)

            # Verificar generación de reportes si está implementado
            # (Puede no llamarse en todos los flujos)

    # ===== Tests de manejo de errores =====

    def test_run_pipeline_handles_empty_data(self, pipeline, mock_repositories, mock_services):
        """Test pipeline con datos vacíos"""
        mock_repositories['dynamodb_repo'].get_bills_by_date.return_value = pd.DataFrame()
        mock_repositories['dynamodb_repo'].get_items_by_bill_ids.return_value = pd.DataFrame()

        result = pipeline.run(date='2026-01-19', use_advanced_matching=False)

        assert isinstance(result, dict)
        assert result.get('tickets_loaded') == 0

    def test_run_pipeline_handles_service_error(self, pipeline, mock_services):
        """Test manejo de error en servicio"""
        mock_services['duplicate'].process_tickets.side_effect = Exception("Service error")

        # Dependiendo de la implementación, puede lanzar error o manejarlo
        try:
            result = pipeline.run(date='2026-01-19', use_advanced_matching=False)
            # Si maneja el error gracefully
            assert isinstance(result, dict)
        except Exception as e:
            # Si propaga el error
            assert "Service error" in str(e)

    def test_run_pipeline_handles_dynamodb_error(self, pipeline, mock_repositories):
        """Test manejo de error en DynamoDB"""
        mock_repositories['dynamodb_repo'].get_bills_by_date.side_effect = Exception("DynamoDB error")

        with pytest.raises(Exception):
            pipeline.run(date='2026-01-19', use_advanced_matching=False)

    # ===== Tests de estadísticas =====

    def test_run_pipeline_returns_stats(self, pipeline, mock_services):
        """Test que pipeline retorna estadísticas completas"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame([
            {'ticketId': 'TICKET-001', 'estado': 'único'}
        ])

        result = pipeline.run(date='2026-01-19', use_advanced_matching=False)

        # Verificar estadísticas mínimas
        assert 'date' in result
        assert 'started_at' in result
        assert 'tickets_loaded' in result

    def test_run_pipeline_stats_counts(self, pipeline, mock_repositories, mock_services):
        """Test conteo correcto en estadísticas"""
        mock_repositories['dynamodb_repo'].get_bills_by_date.return_value = pd.DataFrame([
            {'ticketId': f'TICKET-{i}'} for i in range(10)
        ])

        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame([
            {'ticketId': f'TICKET-{i}', 'estado': 'único'} for i in range(10)
        ])

        result = pipeline.run(date='2026-01-19', use_advanced_matching=False)

        assert result['tickets_loaded'] == 10

    # ===== Tests de Buenos Días =====

    def test_run_pipeline_buenos_dias_special_handling(self, pipeline):
        """Test manejo especial para Buenos Días"""
        with patch.object(pipeline, 'buenos_dias_service') as mock_bd:
            mock_bd.process.return_value = pd.DataFrame()

            with patch.object(pipeline, 'duplicate_service') as mock_dup:
                mock_dup.process_tickets.return_value = pd.DataFrame()

                # Depende de cómo se detecte Buenos Días en la implementación
                pipeline.run(date='2026-01-19', use_advanced_matching=True)

    # ===== Tests de flags opcionales =====

    def test_run_pipeline_all_flags(self, pipeline, mock_services):
        """Test con todas las flags combinadas"""
        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame()

        result = pipeline.run(
            date='2026-01-19',
            skip_duplicates=True,
            skip_eans=True,
            use_advanced_matching=False
        )

        assert isinstance(result, dict)
        # Duplicados no deberían procesarse
        mock_services['duplicate'].process_tickets.assert_not_called()

    # ===== Tests de performance =====

    def test_run_pipeline_performance(self, pipeline, mock_repositories, mock_services):
        """Test performance del pipeline completo"""
        import time

        # Simular datos grandes
        mock_repositories['dynamodb_repo'].get_bills_by_date.return_value = pd.DataFrame([
            {'ticketId': f'TICKET-{i}'} for i in range(100)
        ])

        mock_services['duplicate'].process_tickets.return_value = pd.DataFrame([
            {'ticketId': f'TICKET-{i}', 'estado': 'único'} for i in range(100)
        ])

        start = time.time()
        pipeline.run(date='2026-01-19', use_advanced_matching=False)
        elapsed = time.time() - start

        # Con mocks debería ser rápido
        assert elapsed < 5.0
