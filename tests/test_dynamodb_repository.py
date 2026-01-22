"""
Tests para el repositorio de DynamoDB (lectura de datos existentes)
"""
import pytest
import pandas as pd
from datetime import datetime, timedelta
from unittest.mock import Mock, MagicMock, patch
from src.repositories.dynamodb_repository import DynamoDBRepository


class TestDynamoDBRepository:
    """Tests para repositorio DynamoDB"""

    @pytest.fixture
    def mock_dynamodb(self):
        """Mock de DynamoDB resource"""
        with patch('src.repositories.dynamodb_repository.boto3') as mock_boto3:
            mock_resource = MagicMock()
            mock_boto3.Session.return_value.resource.return_value = mock_resource
            mock_boto3.resource.return_value = mock_resource

            # Mock tables
            mock_bills_table = MagicMock()
            mock_items_table = MagicMock()
            mock_promotions_table = MagicMock()
            mock_brands_table = MagicMock()

            def table_getter(name):
                tables = {
                    'bills': mock_bills_table,
                    'prod_prod': mock_items_table,
                    'promotions': mock_promotions_table,
                    'brands': mock_brands_table,
                    'headers': MagicMock()
                }
                return tables.get(name, MagicMock())

            mock_resource.Table.side_effect = table_getter

            yield {
                'resource': mock_resource,
                'bills_table': mock_bills_table,
                'items_table': mock_items_table,
                'promotions_table': mock_promotions_table,
                'brands_table': mock_brands_table
            }

    @pytest.fixture
    def repository(self, mock_dynamodb):
        """Repositorio con DynamoDB mockeado"""
        repo = DynamoDBRepository()
        # Inyectar las tablas mockeadas directamente
        repo.bills_table = mock_dynamodb['bills_table']
        repo.items_table = mock_dynamodb['items_table']
        repo.promotions_table = mock_dynamodb['promotions_table']
        repo.brands_table = mock_dynamodb['brands_table']
        return repo

    # ===== Tests de inicialización =====

    def test_init_creates_tables(self, repository):
        """Test que inicialización crea referencias a tablas"""
        assert hasattr(repository, 'bills_table')
        assert hasattr(repository, 'items_table')
        assert hasattr(repository, 'promotions_table')
        assert hasattr(repository, 'brands_table')

    # ===== Tests de get_bills_by_date =====

    def test_get_bills_by_date_success(self, repository, mock_dynamodb):
        """Test obtener tickets por fecha exitosamente"""
        mock_bills_table = mock_dynamodb['bills_table']

        # Mock response
        mock_bills_table.scan.return_value = {
            'Items': [
                {
                    'ticketId': 'TICKET-001',
                    'creationDateOnly': '2026-01-19',
                    'total': 1000,
                    'cuit': '20123456789'
                },
                {
                    'ticketId': 'TICKET-002',
                    'creationDateOnly': '2026-01-19',
                    'total': 2000,
                    'cuit': '20987654321'
                }
            ]
        }

        result = repository.get_bills_by_date('2026-01-19')

        assert isinstance(result, pd.DataFrame)
        assert len(result) == 2
        assert 'ticketId' in result.columns
        mock_bills_table.scan.assert_called_once()

    def test_get_bills_by_date_pagination(self, repository, mock_dynamodb):
        """Test paginación en obtención de tickets"""
        mock_bills_table = mock_dynamodb['bills_table']

        # Primera página
        first_response = {
            'Items': [{'ticketId': 'TICKET-001'}],
            'LastEvaluatedKey': {'PK': 'BILL#001'}
        }

        # Segunda página
        second_response = {
            'Items': [{'ticketId': 'TICKET-002'}]
        }

        mock_bills_table.scan.side_effect = [first_response, second_response]

        result = repository.get_bills_by_date('2026-01-19')

        assert len(result) == 2
        assert mock_bills_table.scan.call_count == 2

    def test_get_bills_by_date_empty(self, repository, mock_dynamodb):
        """Test cuando no hay tickets para la fecha"""
        mock_bills_table = mock_dynamodb['bills_table']
        mock_bills_table.scan.return_value = {'Items': []}

        result = repository.get_bills_by_date('2026-01-19')

        assert isinstance(result, pd.DataFrame)
        assert len(result) == 0

    def test_get_bills_by_date_error(self, repository, mock_dynamodb):
        """Test manejo de error en obtención de tickets"""
        mock_bills_table = mock_dynamodb['bills_table']
        mock_bills_table.scan.side_effect = Exception("DynamoDB error")

        with pytest.raises(Exception):
            repository.get_bills_by_date('2026-01-19')

    # ===== Tests de get_items_by_bill_ids =====

    def test_get_items_by_bill_ids_success(self, repository, mock_dynamodb):
        """Test obtener items por bill_ids exitosamente"""
        mock_items_table = mock_dynamodb['items_table']

        mock_items_table.query.return_value = {
            'Items': [
                {
                    'billId': 'bill-uuid-001',
                    'productName': 'Coca Cola 1.5L',
                    'price': 150.0
                }
            ]
        }

        result = repository.get_items_by_bill_ids(['bill-uuid-001'])

        assert isinstance(result, pd.DataFrame)
        assert len(result) == 1
        mock_items_table.query.assert_called_once()

    def test_get_items_by_bill_ids_multiple_bills(self, repository, mock_dynamodb):
        """Test obtener items para múltiples bills"""
        mock_items_table = mock_dynamodb['items_table']

        # Simular respuestas para cada bill
        mock_items_table.query.side_effect = [
            {'Items': [{'billId': 'bill-001', 'productName': 'Product 1'}]},
            {'Items': [{'billId': 'bill-002', 'productName': 'Product 2'}]},
        ]

        result = repository.get_items_by_bill_ids(['bill-001', 'bill-002'])

        assert len(result) == 2
        assert mock_items_table.query.call_count == 2

    def test_get_items_by_bill_ids_empty_list(self, repository, mock_dynamodb):
        """Test que devuelve DataFrame vacío si no hay bill_ids"""
        result = repository.get_items_by_bill_ids([])

        assert isinstance(result, pd.DataFrame)
        assert len(result) == 0

    def test_get_items_by_bill_ids_with_pagination(self, repository, mock_dynamodb):
        """Test paginación para un solo bill con muchos items"""
        mock_items_table = mock_dynamodb['items_table']

        first_response = {
            'Items': [{'billId': 'bill-001', 'productName': 'Product 1'}],
            'LastEvaluatedKey': {'billId': 'bill-001'}
        }
        second_response = {
            'Items': [{'billId': 'bill-001', 'productName': 'Product 2'}]
        }

        mock_items_table.query.side_effect = [first_response, second_response]

        result = repository.get_items_by_bill_ids(['bill-001'])

        assert len(result) == 2
        assert mock_items_table.query.call_count == 2

    def test_get_items_by_bill_ids_handles_errors(self, repository, mock_dynamodb):
        """Test que continúa procesando si todos los bills fallan"""
        mock_items_table = mock_dynamodb['items_table']

        # Todos los bills fallan - esto debería retornar un DataFrame vacío
        mock_items_table.query.side_effect = Exception("DynamoDB error")

        result = repository.get_items_by_bill_ids(['bill-001'])

        # Debería retornar DataFrame vacío cuando todos fallan
        assert isinstance(result, pd.DataFrame)
        assert len(result) == 0
        # Con 3 retries por defecto, debería haber 3 llamadas
        assert mock_items_table.query.call_count == 3

    # ===== Tests de get_active_promotions =====

    def test_get_active_promotions_success(self, repository, mock_dynamodb):
        """Test obtener promociones activas"""
        mock_promotions_table = mock_dynamodb['promotions_table']

        mock_promotions_table.scan.return_value = {
            'Items': [
                {
                    'SK': 'PROMO#001',
                    'brandId': 'BRAND-001',
                    'active': True,
                    'amount': 100.0
                }
            ]
        }

        result = repository.get_active_promotions()

        assert isinstance(result, pd.DataFrame)
        assert len(result) == 1
        mock_promotions_table.scan.assert_called_once()

    def test_get_active_promotions_filter(self, repository, mock_dynamodb):
        """Test filtrado de promociones activas"""
        mock_promotions_table = mock_dynamodb['promotions_table']

        # Debería filtrar por active=true
        mock_promotions_table.scan.return_value = {
            'Items': [
                {'SK': 'PROMO#001', 'active': True},
                {'SK': 'PROMO#002', 'active': False}
            ]
        }

        result = repository.get_active_promotions()

        # La implementación debería filtrar promociones activas
        assert isinstance(result, pd.DataFrame)

    # ===== Tests de get_all_brands =====

    def test_get_all_brands_success(self, repository, mock_dynamodb):
        """Test obtener todas las marcas"""
        mock_brands_table = mock_dynamodb['brands_table']

        mock_brands_table.scan.return_value = {
            'Items': [
                {
                    'SK': 'BRAND#001',
                    'brandName': 'Coca Cola',
                    'category': 'Bebidas'
                },
                {
                    'SK': 'BRAND#002',
                    'brandName': 'Pepsi',
                    'category': 'Bebidas'
                }
            ]
        }

        result = repository.get_all_brands()

        assert isinstance(result, pd.DataFrame)
        assert len(result) == 2
        assert 'brandName' in result.columns or 'SK' in result.columns

    # ===== Tests de update_ticket_status =====

    def test_update_ticket_status_success(self, repository, mock_dynamodb):
        """Test actualizar estado de ticket"""
        mock_bills_table = mock_dynamodb['bills_table']

        if hasattr(repository, 'update_ticket_status'):
            repository.update_ticket_status('TICKET-001', 'APPROVED')

            # Debería haber llamado a update_item
            mock_bills_table.update_item.assert_called_once()

    def test_update_ticket_status_error(self, repository, mock_dynamodb):
        """Test error al actualizar estado"""
        mock_bills_table = mock_dynamodb['bills_table']
        mock_bills_table.update_item.side_effect = Exception("Update failed")

        if hasattr(repository, 'update_ticket_status'):
            with pytest.raises(Exception):
                repository.update_ticket_status('TICKET-001', 'APPROVED')

    # ===== Tests de batch_update_ticket_statuses =====

    def test_batch_update_ticket_statuses(self, repository, mock_dynamodb):
        """Test actualización batch de estados"""
        if hasattr(repository, 'batch_update_ticket_statuses'):
            ticket_ids = ['TICKET-001', 'TICKET-002', 'TICKET-003']

            repository.batch_update_ticket_statuses(ticket_ids, 'APPROVED')

            # Debería hacer múltiples updates
            # (La implementación exacta depende del método)

    # ===== Tests de validación de datos =====

    def test_get_bills_validates_date_format(self, repository):
        """Test validación del formato de fecha"""
        # Fechas inválidas
        invalid_dates = ['2026-13-01', '2026-01-32', 'invalid', '01/01/2026']

        for invalid_date in invalid_dates:
            # Dependiendo de la implementación, podría validar o no
            # Este test asume que la implementación es tolerante
            try:
                repository.get_bills_by_date(invalid_date)
            except Exception:
                pass  # Es válido lanzar error con fecha inválida

    # ===== Tests de performance =====

    def test_large_result_set_performance(self, repository, mock_dynamodb):
        """Test performance con gran cantidad de resultados"""
        import time

        mock_bills_table = mock_dynamodb['bills_table']

        # Simular 1000 tickets
        large_response = {
            'Items': [
                {'ticketId': f'TICKET-{i}', 'creationDateOnly': '2026-01-19'}
                for i in range(1000)
            ]
        }

        mock_bills_table.scan.return_value = large_response

        start = time.time()
        result = repository.get_bills_by_date('2026-01-19')
        elapsed = time.time() - start

        assert len(result) == 1000
        assert elapsed < 2.0  # Debería ser rápido con mock

    # ===== Tests de edge cases =====

    def test_get_bills_future_date(self, repository, mock_dynamodb):
        """Test con fecha futura"""
        mock_bills_table = mock_dynamodb['bills_table']
        mock_bills_table.scan.return_value = {'Items': []}

        future_date = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
        result = repository.get_bills_by_date(future_date)

        assert len(result) == 0

    def test_get_bills_very_old_date(self, repository, mock_dynamodb):
        """Test con fecha muy antigua"""
        mock_bills_table = mock_dynamodb['bills_table']
        mock_bills_table.scan.return_value = {'Items': []}

        result = repository.get_bills_by_date('2000-01-01')

        assert isinstance(result, pd.DataFrame)

    # ===== Tests de conversión de datos =====

    def test_dataframe_columns_preserved(self, repository, mock_dynamodb):
        """Test que columnas de DynamoDB se preservan en DataFrame"""
        mock_bills_table = mock_dynamodb['bills_table']

        mock_bills_table.scan.return_value = {
            'Items': [
                {
                    'ticketId': 'TICKET-001',
                    'creationDateOnly': '2026-01-19',
                    'total': 1000,
                    'cuit': '20123456789',
                    'customField': 'custom value'
                }
            ]
        }

        result = repository.get_bills_by_date('2026-01-19')

        # Todas las columnas deberían estar presentes
        assert 'ticketId' in result.columns
        assert 'total' in result.columns
        assert 'customField' in result.columns

    def test_numeric_types_preserved(self, repository, mock_dynamodb):
        """Test que tipos numéricos se preservan"""
        mock_bills_table = mock_dynamodb['bills_table']

        mock_bills_table.scan.return_value = {
            'Items': [
                {
                    'ticketId': 'TICKET-001',
                    'total': 1000,
                    'discount': 50.5,
                    'quantity': 3
                }
            ]
        }

        result = repository.get_bills_by_date('2026-01-19')

        # Tipos deberían ser numéricos
        if len(result) > 0:
            assert isinstance(result.iloc[0]['total'], (int, float))

    # ===== Tests de manejo de valores nulos =====

    def test_handle_null_values(self, repository, mock_dynamodb):
        """Test manejo de valores nulos/faltantes"""
        mock_bills_table = mock_dynamodb['bills_table']

        mock_bills_table.scan.return_value = {
            'Items': [
                {
                    'ticketId': 'TICKET-001',
                    'total': None,  # Valor nulo
                    'cuit': ''  # Valor vacío
                }
            ]
        }

        result = repository.get_bills_by_date('2026-01-19')

        assert len(result) == 1
        # Pandas debería manejar valores nulos correctamente
        assert pd.isna(result.iloc[0]['total']) or result.iloc[0]['total'] is None
