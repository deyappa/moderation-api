# Tests - Moderation API

Documentación completa de tests para el sistema de moderación.

## 📁 Estructura de Tests

```
tests/
├── conftest.py                              # Configuración compartida de pytest
├── test_ean_normalization.py               # Tests de normalización de EANs
├── test_duplicate_detection.py             # Tests de detección de duplicados
├── test_product_matching.py                # Tests de matching básico
├── test_product_matching_advanced.py       # Tests de matching con embeddings
├── test_embedding_service.py               # Tests de servicio de embeddings
├── test_promotion_service.py               # Tests de promociones
├── test_dynamodb_repository.py             # Tests de repositorio DynamoDB
├── test_moderation_dynamodb_repository.py  # Tests de repositorio de moderación
└── test_moderation_pipeline.py             # Tests de integración del pipeline
```

## 🚀 Ejecutar Tests

### Setup inicial

```bash
# Activar entorno virtual
source .venv/bin/activate

# Instalar dependencias (si no lo hiciste)
pip install -r requirements.txt
```

### Ejecutar todos los tests

```bash
# Con coverage completo
pytest

# Sin coverage
pytest --no-cov

# Verbose (más detalle)
pytest -v

# Muy verbose (máximo detalle)
pytest -vv
```

### Ejecutar tests específicos

```bash
# Un archivo específico
pytest tests/test_ean_normalization.py

# Una clase específica
pytest tests/test_ean_normalization.py::TestEANNormalization

# Un test específico
pytest tests/test_ean_normalization.py::TestEANNormalization::test_validate_ean13_valid

# Por patrón de nombre
pytest -k "ean"  # Todos los tests con 'ean' en el nombre
pytest -k "not slow"  # Todos excepto los lentos
```

### Ejecutar por markers

```bash
# Solo tests unitarios
pytest -m unit

# Solo tests de integración
pytest -m integration

# Excluir tests lentos
pytest -m "not slow"

# Excluir tests que requieren AWS
pytest -m "not requires_aws"
```

### Ejecutar con opciones específicas

```bash
# Detener en el primer error
pytest -x

# Mostrar solo errores (menos verbose)
pytest -q

# Mostrar print statements
pytest -s

# Ejecutar en paralelo (requiere pytest-xdist)
pytest -n auto

# Re-ejecutar solo tests fallidos
pytest --lf
```

## 📊 Coverage

### Generar reporte de coverage

```bash
# Reporte en terminal
pytest --cov=src --cov-report=term-missing

# Reporte HTML (se abre en navegador)
pytest --cov=src --cov-report=html
open htmlcov/index.html

# Reporte XML (para CI/CD)
pytest --cov=src --cov-report=xml
```

### Ver coverage por módulo

```bash
# Coverage solo de un módulo
pytest --cov=src.services.ean_normalization tests/test_ean_normalization.py

# Coverage de múltiples módulos
pytest --cov=src.services --cov=src.repositories
```

### Métricas de coverage objetivo

- **Global**: ≥ 80%
- **Servicios críticos**: ≥ 90%
- **Repositories**: ≥ 85%
- **Pipeline**: ≥ 75%

## 🧪 Tipos de Tests

### Tests Unitarios (Unit)

Prueban funciones/métodos individuales de forma aislada.

```python
@pytest.mark.unit
def test_validate_ean13_valid(service):
    assert service.validate_ean13("7790310082737") is True
```

**Características**:
- Rápidos (< 100ms)
- Sin dependencias externas
- Usan mocks para dependencias
- Alta cobertura de casos edge

### Tests de Integración (Integration)

Prueban la interacción entre múltiples componentes.

```python
@pytest.mark.integration
def test_run_pipeline_success(pipeline):
    result = pipeline.run(date='2026-01-19')
    assert result['status'] == 'completed'
```

**Características**:
- Más lentos (< 5s)
- Pueden usar mocks de servicios externos
- Verifican flujos completos
- Prueban integraciones reales

### Tests que Requieren AWS (Requires AWS)

Tests que necesitan credenciales AWS reales (generalmente deshabilitados en CI).

```python
@pytest.mark.requires_aws
def test_save_to_real_dynamodb(repository):
    # Test real con DynamoDB
    pass
```

**Características**:
- Requieren credenciales válidas
- Pueden modificar datos reales
- Se ejecutan solo en local
- Útiles para validación pre-deploy

## 🔧 Fixtures Disponibles

### Fixtures globales (conftest.py)

```python
# Variables de entorno mockeadas
def test_something(mock_env_vars):
    assert os.environ['AWS_REGION'] == 'us-east-1'

# Datos de ticket de muestra
def test_with_ticket(sample_ticket_data):
    assert sample_ticket_data['ticketId'] == 'TICKET-001'

# Datos de producto de muestra
def test_with_product(sample_product_data):
    assert sample_product_data['ean'] == '7790310082737'

# Datos de promoción de muestra
def test_with_promotion(sample_promotion_data):
    assert sample_promotion_data['discount'] == 10.0
```

### Fixtures por archivo

Cada archivo de test puede definir sus propias fixtures:

```python
@pytest.fixture
def service():
    return EANNormalizationService()

@pytest.fixture
def mock_s3_client():
    # Mock del cliente S3
    pass
```

## 🐛 Debugging Tests

### Con pdb

```bash
# Entrar a debugger en error
pytest --pdb

# Entrar a debugger en cada test
pytest --trace
```

### Con prints

```bash
# Mostrar prints incluso si el test pasa
pytest -s

# Capturar solo stderr
pytest --capture=sys
```

### Con logs

```python
import logging

def test_with_logs(caplog):
    caplog.set_level(logging.INFO)
    # ... código que loguea ...
    assert "mensaje esperado" in caplog.text
```

## 📈 Mejores Prácticas

### 1. Nombrado de tests

```python
# ✅ Bueno - Descriptivo y claro
def test_validate_ean13_returns_true_for_valid_code():
    pass

# ❌ Malo - Poco descriptivo
def test_ean():
    pass
```

### 2. Arrange-Act-Assert

```python
def test_normalize_ean():
    # Arrange - Preparar datos
    service = EANNormalizationService()
    ean = "07790310082737"

    # Act - Ejecutar acción
    result = service.normalize_ean(ean)

    # Assert - Verificar resultado
    assert result == "7790310082737"
```

### 3. Un concepto por test

```python
# ✅ Bueno - Prueba una cosa
def test_normalize_ean_removes_leading_zero():
    assert service.normalize_ean("07790310082737") == "7790310082737"

def test_normalize_ean_validates_checksum():
    assert service.normalize_ean("1234567890123") is None

# ❌ Malo - Prueba múltiples cosas
def test_normalize_ean():
    assert service.normalize_ean("07790310082737") == "7790310082737"
    assert service.normalize_ean("1234567890123") is None
    assert service.normalize_ean("") is None
```

### 4. Usar mocks apropiadamente

```python
# ✅ Bueno - Mock de dependencias externas
@patch('boto3.client')
def test_download_from_s3(mock_boto3):
    # Mock solo S3, no la lógica del servicio
    pass

# ❌ Malo - Mock de todo
@patch('src.services.embedding_service.EmbeddingService.get_catalog')
def test_something(mock_get_catalog):
    # No estás testeando nada real
    pass
```

### 5. Tests independientes

```python
# ✅ Bueno - Cada test es independiente
def test_case_1():
    service = MyService()
    result = service.do_something()
    assert result == expected

def test_case_2():
    service = MyService()
    result = service.do_other_thing()
    assert result == expected

# ❌ Malo - Tests dependen uno del otro
class TestMyService:
    service = None

    def test_case_1(self):
        self.service = MyService()
        self.service.do_something()

    def test_case_2(self):
        # Depende del estado de test_case_1
        self.service.do_other_thing()
```

## 🔄 Integración Continua

### GitHub Actions (ejemplo)

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v2

      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: |
          pip install -r requirements.txt

      - name: Run tests
        run: |
          pytest --cov=src --cov-report=xml

      - name: Upload coverage
        uses: codecov/codecov-action@v2
        with:
          file: ./coverage.xml
```

## 📚 Recursos

- [Pytest Docs](https://docs.pytest.org/)
- [Pytest-cov Docs](https://pytest-cov.readthedocs.io/)
- [Mocking Guide](https://docs.python.org/3/library/unittest.mock.html)
- [Testing Best Practices](https://docs.pytest.org/en/stable/goodpractices.html)

## ❓ Troubleshooting

### Error: "No module named src"

```bash
# Asegúrate de estar en el directorio raíz
cd /path/to/moderation-api

# Reinstala en modo editable
pip install -e .
```

### Error: Coverage no funciona

```bash
# Reinstala pytest-cov
pip install --upgrade pytest-cov

# Verifica pytest.ini existe
ls pytest.ini
```

### Tests lentos

```bash
# Identifica tests lentos
pytest --durations=10

# Ejecuta solo tests rápidos
pytest -m "not slow"
```

### Memoria insuficiente

```bash
# Ejecuta tests en grupos más pequeños
pytest tests/test_ean*.py
pytest tests/test_duplicate*.py

# Limita workers en paralelo
pytest -n 2  # Solo 2 workers
```
