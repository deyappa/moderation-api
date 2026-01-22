# 🚀 Deyappa Moderation API

Sistema de moderación automatizada de tickets de cashback. Refactorización del notebook Jupyter original a código Python moderno, modular y **100% serverless**.

## 📋 Tabla de Contenidos

- [Características](#características)
- [Requisitos](#requisitos)
- [Instalación Rápida](#instalación-rápida)
- [Configuración](#configuración)
- [Uso](#uso)
- [Arquitectura](#arquitectura)
- [Desarrollo](#desarrollo)
- [Testing](#testing)

---

## ✨ Características

- ✅ **Detección de duplicados** con múltiples criterios (claves, productos, total)
- ✅ **Normalización de EANs** con validación GS1 (EAN-13, EAN-8, UPC-A, ITF-14)
- ✅ **Matching de productos** con embeddings vectoriales (FAISS)
- ✅ **Aplicación de promociones** automática
- ✅ **Generación de reportes** para banco y auditoría
- ✅ **Trazabilidad completa** en DynamoDB
- ✅ **CLI intuitivo** con Rich para output bonito
- ✅ **Dashboard web Streamlit** para revisión manual de casos problemáticos
- ✅ **100% Serverless** - DynamoDB + S3 (sin bases de datos locales)

---

## 📦 Requisitos

- **Python 3.11+** ([Descargar aquí](https://www.python.org/downloads/))
- **AWS Credentials** con acceso a DynamoDB y S3
- **Git** para clonar el repositorio

---

## 🚀 Instalación Rápida

### Setup en 5 minutos

```bash
# 1. Clonar el repositorio
git clone https://github.com/deyappa/moderation-api.git
cd moderation-api

# 2. Crear entorno virtual de Python
python -m venv .venv

# 3. Activar entorno virtual
source .venv/bin/activate  # Mac/Linux
# .venv\Scripts\activate   # Windows

# 4. Instalar dependencias
pip install -r requirements.txt

# 5. Configurar credenciales AWS
cp .env.example .env
nano .env  # Editar con tus credenciales AWS

# 6. Verificar que funciona
python -m src.cli info

# 7. ¡Listo! Procesar tickets
python -m src.cli process-day
```

**Nota para moderadores:** Ver [QUICKSTART.md](QUICKSTART.md) para guía paso a paso con capturas de pantalla.

---

## ⚙️ Configuración

### Archivo `.env`

Copia el archivo de ejemplo y edita con tus credenciales:

```bash
cp .env.example .env
nano .env  # o vim, code, notepad, etc.
```

Configuración requerida:

```bash
# AWS Configuration (REQUERIDO)
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=AKIA...tu_access_key_aqui
AWS_SECRET_ACCESS_KEY=abc123...tu_secret_key_aqui

# DynamoDB Tables - Lectura de tickets existentes
DYNAMODB_BILLS_TABLE=bills
DYNAMODB_ITEMS_TABLE=prod_prod
DYNAMODB_PROMOTIONS_TABLE=promotions
DYNAMODB_BRANDS_TABLE=brands

# DynamoDB Tables - Moderación (creadas previamente)
DYNAMODB_MODERATION_RESULTS_TABLE=moderation-results
DYNAMODB_MODERATION_AUDIT_TABLE=moderation-audit-log
DYNAMODB_MODERATION_BATCHES_TABLE=moderation-batch-runs

# S3 Buckets
S3_ASSETS_BUCKET=deyappa-moderation-assets
S3_REPORTS_BUCKET=deyappa-moderation-reports

# Environment
ENVIRONMENT=development
```

### Verificar Configuración

```bash
python -m src.cli info
```

Deberías ver:

```
⚙️  Configuración del Sistema
┏━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━┓
┃ Setting              ┃ Value             ┃
┡━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━┩
│ Environment          │ development       │
│ AWS Region           │ us-east-1         │
│ DynamoDB Bills Table │ bills             │
│ DynamoDB Items Table │ prod_prod         │
│ S3 Assets Bucket     │ deyappa-modera... │
│ S3 Reports Bucket    │ deyappa-modera... │
└──────────────────────┴───────────────────┘
```

---

## 🎯 Uso

### Activar Entorno Virtual (Siempre primero)

Antes de ejecutar cualquier comando, asegúrate de activar el entorno virtual:

```bash
cd moderation-api

# Mac/Linux
source .venv/bin/activate

# Windows
.venv\Scripts\activate
```

Verás `(.venv)` al inicio de tu terminal cuando esté activo.

### Comandos Principales

#### 1. Procesar Tickets del Día

```bash
# Procesar tickets del día anterior (automático)
python -m src.cli process-day

# Procesar fecha específica
python -m src.cli process-day --date 2026-01-18

# Opciones para procesar más rápido
python -m src.cli process-day --skip-duplicates  # Omitir duplicados
python -m src.cli process-day --skip-eans        # Omitir normalización EANs
```

#### 2. Dashboard de Revisión (Streamlit)

```bash
# Iniciar dashboard web para revisión manual
streamlit run streamlit_app.py

# El dashboard se abrirá en http://localhost:8501
```

**Características del Dashboard:**
- 📊 Vista general de estadísticas del día
- ❌ Revisión de tickets sin producto matched
- 🏷️ Corrección de EANs inválidos
- 👥 Validación de duplicados
- 🔎 Búsqueda interactiva en catálogo con embeddings

**Output esperado:**

```
============================================================
🚀 INICIANDO PIPELINE DE MODERACIÓN - 2026-01-18
============================================================

[1/8] 📥 Cargando datos desde DynamoDB...
   ✅ Cargados 1,247 tickets, 8,932 items

[2/8] 🔍 Detectando duplicados...
   ✅ Detectados 45 duplicados (3.6%)

[3/8] 🏷️  Normalizando EANs...
   ✅ Normalizados 2,890 EANs (2,847 válidos)

[4/8] 🔗 Matching de productos...
   ✅ Matched 2,104 productos

[5/8] 🎁 Aplicando promociones...
   ✅ Aplicadas 342 promociones ($127,450.00)

[6/8] 🚦 Aplicando límites de negocio...

[7/8] 📊 Generando reportes...
   ✅ Generados y subidos 5 reportes

[8/8] ✅ Finalizando...

============================================================
🎉 PIPELINE COMPLETADO EXITOSAMENTE
============================================================

📊 Resumen del Procesamiento
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Tickets procesados:          1,247
Tickets únicos:              1,202
Tickets duplicados:             45
EANs normalizados:           2,890
Productos matched:           2,104
Promociones aplicadas:         342
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📁 Reportes guardados en:
   • Local: output/2026_01_18/
   • S3: s3://deyappa-moderation-reports/reports/2026-01-18/
```

#### 3. Comandos de Utilidad

```bash
# Ver configuración del sistema
python -m src.cli info

# Ver estado del cache de embeddings
python -m src.cli cache-info

# Pre-cargar catálogo y modelos desde S3
python -m src.cli preload-cache

# Probar matching de un producto
python -m src.cli test-matching "leche entera la serenisima"

# Descargar reportes de S3
python -m src.cli download-reports --date 2026-01-18

# Ver ayuda
python -m src.cli --help
python -m src.cli process-day --help
```

---

## 🏗️ Arquitectura

### Arquitectura 100% Serverless

```
┌─────────────────────────────────────────────────┐
│ MODERADORES (Local)                             │
│                                                 │
│   python -m src.cli process-day                 │
│   ↓                                             │
│   Pipeline procesa tickets                      │
└─────────────────────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────┐
│ AWS - DynamoDB (Lectura)                        │
│                                                 │
│   • bills (tickets)                             │
│   • prod_prod (items)                           │
│   • promotions                                  │
│   • brands                                      │
└─────────────────────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────┐
│ AWS - S3                                        │
│                                                 │
│   • deyappa-moderation-assets/                  │
│     - PKL files (catálogo, embeddings, models)  │
│     - Excel Buenos Días                         │
│                                                 │
│   • deyappa-moderation-reports/                 │
│     - Reportes Excel generados                  │
└─────────────────────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────┐
│ AWS - DynamoDB (Escritura)                      │
│                                                 │
│   • moderation-results                          │
│   • moderation-audit-log                        │
│   • moderation-batch-runs                       │
└─────────────────────────────────────────────────┘
```

**Ventajas:**
- ✅ Sin bases de datos locales
- ✅ Datos compartidos entre todos los devs/moderadores
- ✅ Costo ultra bajo (~$0.20-0.50/mes)
- ✅ Sin Docker necesario para moderadores
- ✅ Setup en 5 minutos

### Estructura del Proyecto

```
moderation-api/
├── src/
│   ├── config/           # Configuración
│   │   ├── __init__.py
│   │   ├── settings.py   # Pydantic Settings (DynamoDB + S3)
│   │   └── logger.py     # Rich logger
│   │
│   ├── models/           # Modelos de datos
│   │   ├── __init__.py
│   │   └── domain_models.py     # Pydantic models (validación)
│   │
│   ├── services/         # Lógica de negocio
│   │   ├── __init__.py
│   │   ├── duplicate_detection.py          # Detectar duplicados
│   │   ├── ean_normalization.py            # Normalizar EANs
│   │   ├── product_matching.py             # Matching básico
│   │   ├── product_matching_advanced.py    # Matching con embeddings
│   │   ├── buenos_dias_service.py          # Matching Buenos Días
│   │   ├── embedding_service.py            # Gestión de embeddings
│   │   ├── promotion_service.py            # Aplicar promociones
│   │   ├── report_generator.py             # Generar Excel
│   │   └── moderation_pipeline.py          # Orquestación completa
│   │
│   ├── repositories/     # Acceso a datos (DynamoDB)
│   │   ├── __init__.py
│   │   ├── dynamodb_repository.py            # Leer tickets/items
│   │   └── moderation_dynamodb_repository.py # Guardar resultados
│   │
│   └── cli.py            # CLI con Typer
│
├── tests/                # Tests unitarios
│   ├── __init__.py
│   ├── test_duplicate_detection.py
│   └── test_ean_normalization.py
│
├── output/               # Reportes generados localmente
├── streamlit_app.py      # Dashboard web para revisión manual
├── .env.example          # Template de variables de entorno
├── .gitignore
├── requirements.txt      # Dependencias Python
├── Dockerfile            # (Opcional para producción)
├── QUICKSTART.md         # Guía para moderadores
├── DEVELOPMENT_STATUS.md # Estado del proyecto
└── README.md
```

### Flujo de Procesamiento (8 Pasos)

```
┌─────────────────────────────────────────────────┐
│  1. CLI: python -m src.cli process-day          │
└────────────────────┬────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────┐
│  2. DynamoDBRepository: Lee tickets del día     │
│     • bills table (tickets)                     │
│     • prod_prod table (items)                   │
│     • promotions table (promociones activas)    │
│     • brands table (marcas)                     │
└────────────────────┬────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────┐
│  3. DuplicateDetectionService                   │
│     • Agrupa por CUIT + Punto de Venta          │
│     • Compara por claves, productos, total      │
│     • Output: DataFrame con duplicados marcados │
│     • Guarda en: moderation-results table       │
│     • Actualiza: bills table (status=DUPLICATE) │
└────────────────────┬────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────┐
│  4. EANNormalizationService                     │
│     • Valida checksums GS1                      │
│     • Normaliza (14→13, 13→8)                   │
│     • Corrige errores OCR                       │
│     • Output: DataFrame con EANs normalizados   │
│     • Guarda en: moderation-results table       │
└────────────────────┬────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────┐
│  5. ProductMatchingService                      │
│     • Matching por EAN (prioritario)            │
│     • Matching por nombre fuzzy (fallback)      │
│     • [PENDIENTE] Embeddings + FAISS            │
│     • Output: Productos asignados               │
└────────────────────┬────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────┐
│  6. PromotionService                            │
│     • Aplica promociones por EAN/productId      │
│     • Calcula montos de cashback                │
└────────────────────┬────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────┐
│  7. PromotionService: Límites de negocio        │
│     • Max productos por marca                   │
│     • Max tickets por usuario                   │
└────────────────────┬────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────┐
│  8. ReportGeneratorService                      │
│     • Genera 5 archivos Excel                   │
│     • Guarda local: output/YYYY_MM_DD/          │
│     • Sube a S3: deyappa-moderation-reports/    │
│     • Guarda metadata: moderation-batch-runs    │
└─────────────────────────────────────────────────┘
```

---

## 🛠️ Desarrollo

### Setup de Desarrollo

```bash
# 1. Activar entorno virtual
source .venv/bin/activate

# 2. Instalar dependencias de desarrollo
pip install pytest pytest-cov black isort flake8 mypy ipython
```

### Formatear Código

```bash
# Formatear con black
black src/ tests/

# Ordenar imports con isort
isort src/ tests/
```

### Verificar Código

```bash
# Lint con flake8
flake8 src/ tests/

# Type checking con mypy
mypy src/
```

### Actualizar Código

```bash
# Descargar últimos cambios
git pull

# Activar entorno
source .venv/bin/activate

# Actualizar dependencias si hay cambios
pip install -r requirements.txt
```

### Trabajar en Nueva Feature

```bash
# Crear nueva rama
git checkout -b feature/mi-feature

# Hacer cambios...
# Probar localmente
python -m src.cli process-day --date 2026-01-15

# Formatear código
black src/
isort src/

# Commit
git add .
git commit -m "Add: descripción de cambios"

# Push
git push origin feature/mi-feature
```

---

## 🧪 Testing

### Ejecutar Tests

```bash
# Activar entorno
source .venv/bin/activate

# Ejecutar todos los tests
pytest tests/ -v

# Tests con coverage
pytest tests/ -v --cov=src --cov-report=html

# Test específico
pytest tests/test_ean_normalization.py -v
```

### Ver Reporte de Coverage

```bash
# Abrir en navegador
open htmlcov/index.html  # Mac
# xdg-open htmlcov/index.html  # Linux
# start htmlcov/index.html  # Windows
```

### Escribir Tests

```python
# tests/test_ean_normalization.py
from src.services.ean_normalization import EANNormalizationService

def test_normalize_ean13():
    service = EANNormalizationService()

    # EAN-13 válido
    result = service.normalize_ean("7790310082737")
    assert result == "7790310082737"

    # EAN con ceros de relleno (14 -> 13)
    result = service.normalize_ean("07790310082737")
    assert result == "7790310082737"

    # EAN inválido
    result = service.normalize_ean("invalid")
    assert result is None
```

### Estado Actual de Tests

- ✅ `test_duplicate_detection.py` - Tests básicos implementados
- ✅ `test_ean_normalization.py` - Tests básicos implementados
- ⏳ Tests de integración - Pendiente
- ⏳ Tests de repositories - Pendiente

---

## 🗄️ Tablas DynamoDB

### Tablas de Lectura (Existentes)

#### `bills`
Tickets de usuarios subidos.
- **PK:** userId + billId
- **Contiene:** CUIT, total, fecha, items, etc.

#### `prod_prod`
Items de cada ticket.
- **PK:** billId + itemId
- **Contiene:** EAN, nombre, precio, cantidad

#### `promotions`
Promociones activas.
- **Contiene:** EAN, productId, monto cashback, fechas

#### `brands`
Marcas participantes.

### Tablas de Moderación (Creadas)

#### `moderation-results`
Resultados de moderación por ticket.

**Estructura:**
```
PK: TICKET#{ticketId}
SK: RESULT#{timestamp} | EAN#{timestamp}#{ean}

Atributos:
- status: único/duplicado
- duplicate_of: ticketId del original
- ean_original, ean_normalized, ean_valid
- product_matched_id, match_confidence
- promotion_id, promotion_amount
- created_at, metadata

GSI1PK: USER#{userId}
GSI1SK: DATE#{date}
```

#### `moderation-audit-log`
Log de auditoría de acciones manuales.

**Estructura:**
```
PK: MODERATOR#{moderatorId}
SK: ACTION#{timestamp}

Atributos:
- action: approve/reject/correct
- entity_type: ticket/ean/product
- entity_id
- previous_value, new_value
- created_at
```

#### `moderation-batch-runs`
Registro de ejecuciones del pipeline.

**Estructura:**
```
PK: BATCH#{date}
SK: RUN#{runId}

Atributos:
- status: running/completed/failed
- tickets_processed, tickets_unique, tickets_duplicated
- eans_normalized, eans_valid
- products_matched, promotions_applied
- error_message
- started_at, completed_at
```

### Consultar DynamoDB

```bash
# Activar entorno
source .venv/bin/activate

# Shell interactivo
ipython

# Consultar con boto3
>>> import boto3
>>> dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
>>> table = dynamodb.Table('moderation-results')
>>> response = table.query(
...     KeyConditionExpression='PK = :pk',
...     ExpressionAttributeValues={':pk': 'TICKET#abc123'}
... )
>>> print(response['Items'])
```

---

## 📝 Reportes Generados

El pipeline genera 5 archivos Excel por ejecución:

### 1. `export_final_YYYY_MM_DD.xlsx`
Todos los tickets procesados con su estado final.

**Columnas:** ticketId, userId, status, duplicate_of, ean_normalized, product_matched, promotion_applied, total_cashback

### 2. `ean_promos_YYYY_MM_DD.xlsx`
EANs con promociones aplicadas.

**Columnas:** ticketId, ean, product_name, promotion_id, cashback_amount

### 3. `export_status_YYYY_MM_DD.xlsx`
Resumen de estados de tickets.

**Columnas:** ticketId, status, reason, duplicate_of, created_at

### 4. `promotion_applied_YYYY_MM_DD.xlsx`
Detalle de promociones aplicadas.

**Columnas:** ticketId, userId, promotion_id, ean, amount, date

### 5. `bill_duplicated_YYYY_MM_DD.xlsx`
Tickets marcados como duplicados.

**Columnas:** ticketId, duplicate_of, similarity_score, reason, created_at

**Ubicación:**
- Local: `output/YYYY_MM_DD/`
- S3: `s3://deyappa-moderation-reports/reports/YYYY-MM-DD/`

---

## 📁 Archivos en S3

### Bucket: `deyappa-moderation-assets`

```
assets/
├── df_catalogo_embeddings.pkl   # 95 MB - Catálogo con embeddings
├── df_matched_filtrado.pkl      # 13 MB - Productos matched
├── brand_classifier_xgb.pkl     # 2.2 MB - Clasificador de marcas
├── scaler_embeddings.pkl        # 26 KB - Scaler para embeddings
└── buenos_dias_catalog.xlsx     # Catálogo Buenos Días
```

### Bucket: `deyappa-moderation-reports`

```
reports/
├── 2026-01-18/
│   ├── export_final_2026_01_18.xlsx
│   ├── ean_promos_2026_01_18.xlsx
│   ├── export_status_2026_01_18.xlsx
│   ├── promotion_applied_2026_01_18.xlsx
│   └── bill_duplicated_2026_01_18.xlsx
├── 2026-01-19/
│   └── ...
```

---

## 🚧 Próximas Implementaciones

Ver estado completo en [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md)

### Fase 2: Matching Avanzado (En progreso)
- [ ] `ProductMatchingAdvancedService` - Matching con embeddings + FAISS
- [ ] `BuenosDiasService` - Matching especial para Buenos Días
- [ ] Cargar catálogo desde S3 con cache local
- [ ] Comparar resultados fuzzy vs embeddings

### Fase 3: Testing y Optimización
- [ ] Tests unitarios completos
- [ ] Test de integración end-to-end
- [ ] Optimización de performance (paralelización, cache)
- [ ] Documentación técnica completa
- [ ] CI/CD con GitHub Actions

---

## 🤝 Contribuir

1. Crear branch: `git checkout -b feature/mi-feature`
2. Hacer cambios y commit: `git commit -am 'Add feature'`
3. Formatear código: `black src/ && isort src/`
4. Ejecutar tests: `pytest tests/ -v`
5. Push: `git push origin feature/mi-feature`
6. Crear Pull Request

---

## 🆘 Soporte y Troubleshooting

### Problemas Comunes

**Error: "No module named 'boto3'"**
```bash
# Asegúrate de activar el entorno virtual
source .venv/bin/activate
pip install -r requirements.txt
```

**Error: "AWS credentials not found"**
```bash
# Verifica que .env tenga las credenciales correctas
cat .env | grep AWS_ACCESS_KEY_ID
# Debe mostrar: AWS_ACCESS_KEY_ID=AKIA...
```

**Error: "No tickets found for date"**
```bash
# Prueba con otra fecha donde sepas que hay datos
python -m src.cli process-day --date 2026-01-15
```

**Para más ayuda:**
- Ver [QUICKSTART.md](QUICKSTART.md) para guía detallada

## 🎯 Diferencias con Notebook Original

| Aspecto | Notebook Original | Nueva API |
|---------|------------------|-----------|
| Formato | Jupyter (.ipynb) | Python modular |
| Ejecución | Manual celda por celda | CLI automático |
| Datos | CSVs locales + Google Drive | DynamoDB + S3 serverless |
| Trazabilidad | Sin registro | DynamoDB + auditoría |
| Configuración | Hard-coded en celdas | .env + Pydantic Settings |
| Testing | Sin tests | Pytest + coverage |
| Deployment | Manual en cada máquina | Entorno virtual + Git |
| Costo | $0 (local) | ~$0.20-0.50/mes (serverless) |
| Datos compartidos | No (cada uno su CSV) | Sí (AWS DynamoDB compartido) |

---

## 💰 Costos Estimados

**Arquitectura 100% Serverless:**
- DynamoDB (6 tablas): ~$0.05-0.15/mes
- S3 (assets + reportes): ~$0.10-0.25/mes
- **Total: ~$0.20-0.50/mes**

Sin costos fijos, solo pagas por uso real.

---

## 📄 Licencia

Propiedad de Deyappa. Todos los derechos reservados.

---

**¡Listo para empezar! 🚀**

```bash
# Quick start (5 minutos)
git clone https://github.com/deyappa/moderation-api.git
cd moderation-api
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env  # Agregar credenciales AWS
python -m src.cli process-day
```
