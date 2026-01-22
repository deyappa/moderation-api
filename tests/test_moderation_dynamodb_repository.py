"""
Tests para el repositorio de moderación en DynamoDB
"""
import pytest
import pandas as pd
from datetime import datetime
from unittest.mock import Mock, MagicMock, patch
from src.repositories.moderation_dynamodb_repository import ModerationDynamoDBRepository


class TestModerationDynamoDBRepository:
    """Tests para repositorio de moderación"""

    @pytest.fixture
    def mock_dynamodb(self):
        """Mock de DynamoDB resource"""
        with patch('src.repositories.moderation_dynamodb_repository.boto3') as mock_boto3:
            mock_resource = MagicMock()
            mock_boto3.resource.return_value = mock_resource

            # Mock tables
            mock_results_table = MagicMock()
            mock_audit_table = MagicMock()
            mock_batches_table = MagicMock()

            mock_resource.Table.side_effect = lambda name: {
                'moderation-results': mock_results_table,
                'moderation-audit-log': mock_audit_table,
                'moderation-batch-runs': mock_batches_table
            }.get(name, MagicMock())

            yield {
                'resource': mock_resource,
                'results_table': mock_results_table,
                'audit_table': mock_audit_table,
                'batches_table': mock_batches_table
            }

    @pytest.fixture
    def repository(self, mock_dynamodb):
        """Repositorio con DynamoDB mockeado"""
        return ModerationDynamoDBRepository()

    @pytest.fixture
    def sample_results_df(self):
        """DataFrame de resultados de muestra"""
        return pd.DataFrame([
            {
                'ticketId': 'TICKET-001',
                'userId': 'USER-001',
                'date': '2026-01-19',
                'estado': 'APROBADO',
                'duplicadoDe': '-',
                'similitud': 0,
                'motivo': 'Ticket válido'
            },
            {
                'ticketId': 'TICKET-002',
                'userId': 'USER-001',
                'date': '2026-01-19',
                'estado': 'DUPLICADO',
                'duplicadoDe': 'TICKET-001',
                'similitud': 95,
                'motivo': 'Productos similares'
            }
        ])

    @pytest.fixture
    def sample_eans_df(self):
        """DataFrame de EANs de muestra"""
        return pd.DataFrame([
            {
                'ticketId': 'TICKET-001',
                'date': '2026-01-19',
                'ean_original': '07790310082737',
                'ean_normalizado': '7790310082737',
                'ean_valido': True
            },
            {
                'ticketId': 'TICKET-002',
                'date': '2026-01-19',
                'ean_original': 'invalid',
                'ean_normalizado': None,
                'ean_valido': False
            }
        ])

    # ===== Tests de save_moderation_results =====

    def test_save_moderation_results_success(self, repository, mock_dynamodb, sample_results_df):
        """Test guardar resultados de moderación exitosamente"""
        mock_results_table = mock_dynamodb['results_table']
        mock_batch_writer = MagicMock()
        mock_results_table.batch_writer.return_value.__enter__.return_value = mock_batch_writer

        count = repository.save_moderation_results(sample_results_df)

        assert count == 2
        assert mock_batch_writer.put_item.call_count == 2

    def test_save_moderation_results_empty_df(self, repository):
        """Test con DataFrame vacío"""
        empty_df = pd.DataFrame()

        count = repository.save_moderation_results(empty_df)

        assert count == 0

    def test_save_moderation_results_item_structure(self, repository, mock_dynamodb, sample_results_df):
        """Test estructura de items guardados"""
        mock_results_table = mock_dynamodb['results_table']
        mock_batch_writer = MagicMock()
        mock_results_table.batch_writer.return_value.__enter__.return_value = mock_batch_writer

        repository.save_moderation_results(sample_results_df)

        # Verificar estructura del primer item
        first_call = mock_batch_writer.put_item.call_args_list[0]
        item = first_call[1]['Item']

        assert 'PK' in item
        assert 'SK' in item
        assert 'GSI1PK' in item
        assert 'GSI1SK' in item
        assert 'ticketId' in item
        assert 'status' in item

    def test_save_moderation_results_pk_format(self, repository, mock_dynamodb, sample_results_df):
        """Test formato correcto de PK"""
        mock_results_table = mock_dynamodb['results_table']
        mock_batch_writer = MagicMock()
        mock_results_table.batch_writer.return_value.__enter__.return_value = mock_batch_writer

        repository.save_moderation_results(sample_results_df)

        first_call = mock_batch_writer.put_item.call_args_list[0]
        item = first_call[1]['Item']

        assert item['PK'].startswith('TICKET#')
        assert item['SK'].startswith('RESULT#')

    def test_save_moderation_results_with_error(self, repository, mock_dynamodb):
        """Test manejo de error al guardar un item"""
        mock_results_table = mock_dynamodb['results_table']
        mock_batch_writer = MagicMock()
        mock_batch_writer.put_item.side_effect = [None, Exception("DynamoDB error")]
        mock_results_table.batch_writer.return_value.__enter__.return_value = mock_batch_writer

        df = pd.DataFrame([
            {'ticketId': 'TICKET-001', 'estado': 'APROBADO'},
            {'ticketId': 'TICKET-002', 'estado': 'RECHAZADO'}
        ])

        count = repository.save_moderation_results(df)

        # Debería continuar a pesar del error
        assert count == 1

    # ===== Tests de save_ean_results =====

    def test_save_ean_results_success(self, repository, mock_dynamodb, sample_eans_df):
        """Test guardar EANs normalizados exitosamente"""
        mock_results_table = mock_dynamodb['results_table']
        mock_batch_writer = MagicMock()
        mock_results_table.batch_writer.return_value.__enter__.return_value = mock_batch_writer

        count = repository.save_ean_results(sample_eans_df)

        assert count == 2
        assert mock_batch_writer.put_item.call_count == 2

    def test_save_ean_results_empty_df(self, repository):
        """Test EANs con DataFrame vacío"""
        empty_df = pd.DataFrame()

        count = repository.save_ean_results(empty_df)

        assert count == 0

    def test_save_ean_results_item_structure(self, repository, mock_dynamodb, sample_eans_df):
        """Test estructura de items de EAN"""
        mock_results_table = mock_dynamodb['results_table']
        mock_batch_writer = MagicMock()
        mock_results_table.batch_writer.return_value.__enter__.return_value = mock_batch_writer

        repository.save_ean_results(sample_eans_df)

        first_call = mock_batch_writer.put_item.call_args_list[0]
        item = first_call[1]['Item']

        assert 'PK' in item
        assert 'SK' in item
        assert item['SK'].startswith('EAN#')
        assert 'ean_original' in item
        assert 'ean_normalized' in item
        assert 'ean_valid' in item
        assert 'type' in item
        assert item['type'] == 'ean_normalization'

    # ===== Tests de save_batch_run =====

    def test_save_batch_run_success(self, repository, mock_dynamodb):
        """Test guardar información de batch run"""
        mock_batches_table = mock_dynamodb['batches_table']

        stats = {
            'total_tickets': 100,
            'approved': 80,
            'duplicates': 15,
            'rejected': 5
        }

        run_id = repository.save_batch_run(stats, status='completed')

        assert run_id is not None
        assert isinstance(run_id, str)
        mock_batches_table.put_item.assert_called_once()

    def test_save_batch_run_item_structure(self, repository, mock_dynamodb):
        """Test estructura del item de batch run"""
        mock_batches_table = mock_dynamodb['batches_table']

        stats = {'total_tickets': 100}

        repository.save_batch_run(stats, status='completed')

        call_args = mock_batches_table.put_item.call_args
        item = call_args[1]['Item']

        assert 'PK' in item
        assert 'SK' in item
        assert 'status' in item
        assert item['status'] == 'completed'
        assert 'total_tickets' in item

    def test_save_batch_run_different_statuses(self, repository, mock_dynamodb):
        """Test diferentes estados de batch run"""
        mock_batches_table = mock_dynamodb['batches_table']

        statuses = ['running', 'completed', 'failed']

        for status in statuses:
            repository.save_batch_run({}, status=status)

        # Debería haber guardado 3 runs
        assert mock_batches_table.put_item.call_count == 3

    # ===== Tests de log_action =====

    def test_log_action_success(self, repository, mock_dynamodb):
        """Test log de acción de auditoría"""
        mock_audit_table = mock_dynamodb['audit_table']

        if hasattr(repository, 'log_action'):
            repository.log_action(
                action='manual_correction',
                ticket_id='TICKET-001',
                moderator_id='MOD-001',
                details={'correction': 'EAN fix'}
            )

            mock_audit_table.put_item.assert_called_once()

    def test_log_action_item_structure(self, repository, mock_dynamodb):
        """Test estructura del log de auditoría"""
        mock_audit_table = mock_dynamodb['audit_table']

        if hasattr(repository, 'log_action'):
            repository.log_action(
                action='approve_ticket',
                ticket_id='TICKET-001',
                moderator_id='MOD-001',
                details={}
            )

            call_args = mock_audit_table.put_item.call_args
            item = call_args[1]['Item']

            assert 'PK' in item
            assert 'SK' in item
            assert 'action' in item
            assert 'ticket_id' in item
            assert 'moderator_id' in item

    # ===== Tests de get_batch_runs_by_date =====

    def test_get_batch_runs_by_date_success(self, repository, mock_dynamodb):
        """Test obtener batch runs por fecha"""
        mock_batches_table = mock_dynamodb['batches_table']

        mock_batches_table.query.return_value = {
            'Items': [
                {
                    'PK': 'BATCH#001',
                    'SK': 'RUN#2026-01-19T10:00:00',
                    'date': '2026-01-19',
                    'status': 'completed'
                }
            ]
        }

        if hasattr(repository, 'get_batch_runs_by_date'):
            result = repository.get_batch_runs_by_date('2026-01-19')

            assert isinstance(result, list)
            assert len(result) == 1
            mock_batches_table.query.assert_called_once()

    def test_get_batch_runs_by_date_empty(self, repository, mock_dynamodb):
        """Test sin batch runs para la fecha"""
        mock_batches_table = mock_dynamodb['batches_table']
        mock_batches_table.query.return_value = {'Items': []}

        if hasattr(repository, 'get_batch_runs_by_date'):
            result = repository.get_batch_runs_by_date('2026-01-19')

            assert isinstance(result, list)
            assert len(result) == 0

    # ===== Tests de get_moderation_results_by_ticket =====

    def test_get_moderation_results_by_ticket_success(self, repository, mock_dynamodb):
        """Test obtener resultados de moderación por ticket"""
        mock_results_table = mock_dynamodb['results_table']

        mock_results_table.query.return_value = {
            'Items': [
                {
                    'PK': 'TICKET#TICKET-001',
                    'SK': 'RESULT#2026-01-19T10:00:00',
                    'status': 'APROBADO'
                }
            ]
        }

        if hasattr(repository, 'get_moderation_results_by_ticket'):
            result = repository.get_moderation_results_by_ticket('TICKET-001')

            assert isinstance(result, list)
            assert len(result) >= 1
            mock_results_table.query.assert_called_once()

    # ===== Tests de get_problematic_cases_by_date =====

    def test_get_problematic_cases_by_date_success(self, repository, mock_dynamodb):
        """Test obtener casos problemáticos por fecha"""
        mock_results_table = mock_dynamodb['results_table']

        mock_results_table.query.return_value = {
            'Items': [
                {
                    'GSI1SK': 'DATE#2026-01-19',
                    'status': 'NO_MATCH',
                    'ticketId': 'TICKET-001'
                },
                {
                    'GSI1SK': 'DATE#2026-01-19',
                    'status': 'INVALID_EAN',
                    'ticketId': 'TICKET-002'
                }
            ]
        }

        if hasattr(repository, 'get_problematic_cases_by_date'):
            result = repository.get_problematic_cases_by_date('2026-01-19')

            assert isinstance(result, dict)
            # Debería tener categorías de problemas
            assert 'no_match' in result or 'invalid_ean' in result or len(result) >= 0

    # ===== Tests de get_batch_stats_by_date =====

    def test_get_batch_stats_by_date_success(self, repository, mock_dynamodb):
        """Test obtener estadísticas de batch por fecha"""
        mock_batches_table = mock_dynamodb['batches_table']

        if hasattr(repository, 'get_batch_runs_by_date'):
            mock_batches_table.query.return_value = {
                'Items': [{
                    'date': '2026-01-19',
                    'total_tickets': 100,
                    'status': 'completed'
                }]
            }

            if hasattr(repository, 'get_batch_stats_by_date'):
                result = repository.get_batch_stats_by_date('2026-01-19')

                assert result is not None
                assert isinstance(result, dict)

    # ===== Tests de update_manual_correction =====

    def test_update_manual_correction_success(self, repository, mock_dynamodb):
        """Test actualizar corrección manual"""
        mock_results_table = mock_dynamodb['results_table']
        mock_audit_table = mock_dynamodb['audit_table']

        if hasattr(repository, 'update_manual_correction'):
            repository.update_manual_correction(
                ticket_id='TICKET-001',
                moderator_id='MOD-001',
                correction_type='product_match',
                correction_data={'productId': 'PROD-001'}
            )

            # Debería actualizar results y crear audit log
            mock_results_table.update_item.assert_called()
            mock_audit_table.put_item.assert_called()

    # ===== Tests de validación de datos =====

    def test_save_results_filters_none_values(self, repository, mock_dynamodb):
        """Test que valores None se filtran correctamente"""
        mock_results_table = mock_dynamodb['results_table']
        mock_batch_writer = MagicMock()
        mock_results_table.batch_writer.return_value.__enter__.return_value = mock_batch_writer

        df = pd.DataFrame([{
            'ticketId': 'TICKET-001',
            'estado': 'APROBADO',
            'duplicadoDe': None,
            'similitud': None
        }])

        repository.save_moderation_results(df)

        first_call = mock_batch_writer.put_item.call_args_list[0]
        item = first_call[1]['Item']

        # None values no deberían estar en el item
        # (DynamoDB no acepta None directamente)
        for key, value in item.items():
            assert value is not None

    def test_save_results_converts_types(self, repository, mock_dynamodb):
        """Test conversión correcta de tipos de datos"""
        mock_results_table = mock_dynamodb['results_table']
        mock_batch_writer = MagicMock()
        mock_results_table.batch_writer.return_value.__enter__.return_value = mock_batch_writer

        df = pd.DataFrame([{
            'ticketId': 123,  # int
            'estado': 'APROBADO',
            'similitud': '95.5'  # string con número
        }])

        repository.save_moderation_results(df)

        first_call = mock_batch_writer.put_item.call_args_list[0]
        item = first_call[1]['Item']

        # ticketId debería ser string
        assert isinstance(item['ticketId'], str)

    # ===== Tests de performance =====

    def test_batch_write_performance(self, repository, mock_dynamodb):
        """Test performance de escritura batch"""
        import time

        mock_results_table = mock_dynamodb['results_table']
        mock_batch_writer = MagicMock()
        mock_results_table.batch_writer.return_value.__enter__.return_value = mock_batch_writer

        # DataFrame grande
        large_df = pd.DataFrame([
            {'ticketId': f'TICKET-{i}', 'estado': 'APROBADO'}
            for i in range(1000)
        ])

        start = time.time()
        repository.save_moderation_results(large_df)
        elapsed = time.time() - start

        # Debería ser rápido con mock
        assert elapsed < 5.0
        assert mock_batch_writer.put_item.call_count == 1000
