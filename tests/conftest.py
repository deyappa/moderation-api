"""
Configuración compartida de pytest para todos los tests
"""
import pytest
import os
import sys
from pathlib import Path

# Agregar directorio raíz al path
root_dir = Path(__file__).parent.parent
sys.path.insert(0, str(root_dir))


@pytest.fixture(scope='session')
def test_data_dir():
    """Directorio de datos de prueba"""
    data_dir = Path(__file__).parent / 'test_data'
    data_dir.mkdir(exist_ok=True)
    return data_dir


@pytest.fixture(scope='session')
def mock_env_vars():
    """Variables de entorno mockeadas para tests"""
    original_env = os.environ.copy()

    # Configurar env vars para tests
    os.environ['AWS_REGION'] = 'us-east-1'
    os.environ['AWS_ACCESS_KEY_ID'] = 'test_key'
    os.environ['AWS_SECRET_ACCESS_KEY'] = 'test_secret'
    os.environ['DYNAMODB_BILLS_TABLE'] = 'bills'
    os.environ['DYNAMODB_ITEMS_TABLE'] = 'prod_prod'
    os.environ['DYNAMODB_PROMOTIONS_TABLE'] = 'promotions'
    os.environ['DYNAMODB_BRANDS_TABLE'] = 'brands'
    os.environ['DYNAMODB_HEADERS_TABLE'] = 'headers'
    os.environ['DYNAMODB_MODERATION_RESULTS_TABLE'] = 'moderation-results'
    os.environ['DYNAMODB_MODERATION_AUDIT_TABLE'] = 'moderation-audit-log'
    os.environ['DYNAMODB_MODERATION_BATCHES_TABLE'] = 'moderation-batch-runs'
    os.environ['S3_ASSETS_BUCKET'] = 'test-assets-bucket'
    os.environ['S3_REPORTS_BUCKET'] = 'test-reports-bucket'

    yield os.environ

    # Restaurar env vars originales
    os.environ.clear()
    os.environ.update(original_env)


@pytest.fixture
def sample_ticket_data():
    """Datos de ticket de muestra"""
    return {
        'ticketId': 'TICKET-001',
        'userId': 'USER-001',
        'creationDateOnly': '2026-01-19',
        'cuit': '20123456789',
        'nombreComercio': 'Comercio Test',
        'total': 1000.0,
        'textractMappedToVertexFormat': '''{
            "ticketId": "TICKET-001",
            "numeroDeTicket": "0001",
            "fecha": "2026-01-19",
            "cuit": "20123456789",
            "nombreComercio": "Comercio Test",
            "total": 1000,
            "productos": [
                {"nombre": "Coca Cola 1.5L", "precio": 500, "ean": "7790310082737"},
                {"nombre": "Sprite 1.5L", "precio": 500, "ean": "7790310082744"}
            ]
        }'''
    }


@pytest.fixture
def sample_product_data():
    """Datos de producto de muestra"""
    return {
        'ean': '7790310082737',
        'productName': 'Coca Cola 1.5L',
        'brandId': 'BRAND-001',
        'brandName': 'Coca Cola',
        'category': 'Bebidas',
        'price': 150.0
    }


@pytest.fixture
def sample_promotion_data():
    """Datos de promoción de muestra"""
    from datetime import datetime, timedelta

    today = datetime.now()
    return {
        'promotionId': 'PROMO-001',
        'brandId': 'BRAND-001',
        'productId': 'PROD-001',
        'ean': '7790310082737',
        'discount': 10.0,
        'startDate': (today - timedelta(days=1)).strftime('%Y-%m-%d'),
        'endDate': (today + timedelta(days=30)).strftime('%Y-%m-%d'),
        'maxProductsPerBrand': 5,
        'maxTicketsPerUser': 3,
        'active': True
    }


# Configuración de pytest
def pytest_configure(config):
    """Configuración global de pytest"""
    config.addinivalue_line(
        "markers",
        "slow: marca tests que son lentos"
    )
    config.addinivalue_line(
        "markers",
        "integration: marca tests de integración"
    )
    config.addinivalue_line(
        "markers",
        "unit: marca tests unitarios"
    )
    config.addinivalue_line(
        "markers",
        "requires_aws: marca tests que requieren credenciales AWS"
    )
