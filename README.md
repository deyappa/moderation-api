# 🚀 Deyappa Moderation API

Sistema de moderación automatizada de tickets de cashback. Refactorización del notebook Jupyter original a código Python moderno, modular y **100% serverless**.

## 📋 Tabla de Contenidos

- [Características](#características)
- [Requisitos](#requisitos)
- [Instalación Rápida](#instalación-rápida)
- [Configuración](#configuración)
- [Uso](#uso)
- [API REST](#-api-rest)
- [Arquitectura](#arquitectura)
- [Desarrollo](#desarrollo)
- [Gestión de Dependencias](#-gestión-de-dependencias)
- [Testing](#testing)
- [Troubleshooting](#-soporte-y-troubleshooting)

---

## ✨ Características

- ✅ **Detección de duplicados** con múltiples criterios (claves, productos, total)
- ✅ **Normalización de EANs** con validación GS1 (EAN-13, EAN-8, UPC-A, ITF-14)
- ✅ **Matching de productos** con embeddings vectoriales (FAISS)
- ✅ **Aplicación de promociones** automática
- ✅ **Generación de reportes** para banco y auditoría
- ✅ **Trazabilidad completa** en DynamoDB
- ✅ **CLI intuitivo** con Rich para output bonito
- ✅ **API REST** con FastAPI para integración con otros sistemas
- ✅ **Dashboard web Streamlit** para revisión manual de casos problemáticos
- ✅ **100% Serverless** - DynamoDB + S3 (sin bases de datos locales)

---

## 📦 Requisitos

- **Python 3.11+** ([Descargar aquí](https://www.python.org/downloads/))
- **AWS Credentials** con acceso a DynamoDB y S3
- **Git** para clonar el repositorio

---

## 🚀 Instalación Rápida

### Flujo A: Poetry (Recomendado) ⭐

Poetry es el gestor de dependencias oficial del proyecto. Garantiza versiones exactas y reproducibles.

```bash
# 1. Clonar el repositorio
git clone https://github.com/deyappa/moderation-api.git
cd moderation-api

# 2. Instalar dependencias (Poetry crea el venv automáticamente)
poetry install

# 3. Configurar credenciales AWS
cp .env.example .env
nano .env  # Editar con tus credenciales AWS

# 4. Verificar que funciona
poetry run python -m src.cli info

# 5. ¡Listo! Procesar tickets
poetry run python -m src.cli process-day 2026-01-15 --dryrun
```

### Flujo B: pip + venv (Legacy)

Funciona, pero **solo es confiable si `requirements.txt` está sincronizado con Poetry**.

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

> ⚠️ **Importante:** Si usas el Flujo B, asegúrate de que `requirements.txt` esté actualizado. Ver sección [Gestión de Dependencias](#-gestión-de-dependencias).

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
poetry run python -m src.cli info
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

### Con Poetry (Recomendado)

No necesitas activar el entorno virtual. Usa `poetry run` antes de cada comando:

```bash
cd moderation-api
poetry run python -m src.cli process-day
```

### Con venv Tradicional

Activa el entorno virtual antes de ejecutar comandos:

```bash
cd moderation-api
source .venv/bin/activate  # Mac/Linux
# .venv\Scripts\activate   # Windows

# Verás (.venv) al inicio de tu terminal
python -m src.cli process-day
```

### Comandos Principales

#### 1. Procesar Tickets del Día

```bash
# Procesar tickets del día anterior (automático)
poetry run python -m src.cli process-day

# Procesar fecha específica
poetry run python -m src.cli process-day 2026-01-18

# Modo dry-run (no escribe en DynamoDB/S3)
poetry run python -m src.cli process-day 2026-01-18 --dryrun

# Opciones para procesar más rápido
poetry run python -m src.cli process-day --skip-duplicates  # Omitir duplicados
poetry run python -m src.cli process-day --skip-eans        # Omitir normalización EANs
poetry run python -m src.cli process-day --basic            # Sin embeddings/FAISS
```

#### 2. Dashboard de Revisión (Streamlit)

```bash
# Iniciar dashboard web para revisión manual
poetry run streamlit run streamlit_app.py

# El dashboard se abrirá en http://localhost:8501
```

**Características del Dashboard:**
- 📊 Vista general de estadísticas del día
- ❌ Revisión de tickets sin producto matched
- 🏷️ Corrección de EANs inválidos
- 👥 Validación de duplicados
- 🔎 Búsqueda interactiva en catálogo con embeddings
- 👤 Análisis por usuario (historial, estadísticas)
- 🚨 Detección de fraude (usuarios sospechosos)
- 📋 Aprobación de batch (paso final)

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

#### 3. Aprobar Batch (Paso Final)

```bash
# Preview de lo que se va a aprobar (sin ejecutar)
poetry run python -m src.cli approve-batch 2026-01-18 --dryrun

# Aprobar batch leyendo del Excel local
poetry run python -m src.cli approve-batch 2026-01-18 --from-local

# Aprobar batch leyendo de DynamoDB
poetry run python -m src.cli approve-batch 2026-01-18 --from-dynamo

# Aprobar sin confirmación (para scripts/cron)
poetry run python -m src.cli approve-batch 2026-01-18 --yes

# Especificar moderador
poetry run python -m src.cli approve-batch 2026-01-18 -m "juan.perez"
```

#### 4. Comandos de Utilidad

```bash
# Ver configuración del sistema
poetry run python -m src.cli info

# Ver estado del cache de embeddings
poetry run python -m src.cli cache-info

# Pre-cargar catálogo y modelos desde S3
poetry run python -m src.cli preload-cache

# Probar matching de un producto
poetry run python -m src.cli test-matching "leche entera la serenisima"

# Descargar reportes de S3
poetry run python -m src.cli download-reports --date 2026-01-18

# Ver ayuda
poetry run python -m src.cli --help
poetry run python -m src.cli process-day --help
```

---

## 🌐 API REST

La API REST permite integrar las funcionalidades de moderación con otros sistemas (backend TypeScript, apps móviles, etc.) sin necesidad de ejecutar el pipeline batch completo.

### Iniciar la API

```bash
# Desarrollo (con hot-reload)
poetry run uvicorn src.api.main:app --reload --port 8000

# Producción
poetry run uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --workers 4
```

### Documentación Interactiva

Una vez iniciada la API, accede a la documentación:

| URL | Descripción |
|-----|-------------|
| http://localhost:8000/docs | Swagger UI (interactivo) |
| http://localhost:8000/redoc | ReDoc (documentación) |
| http://localhost:8000/openapi.json | OpenAPI spec |

### Endpoints Disponibles

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| GET | `/api/v1/health` | Health check del servicio |
| GET | `/api/v1/health/ready` | Readiness check (K8s/ECS) |
| POST | `/api/v1/ean/validate` | Validar un código EAN |
| POST | `/api/v1/ean/validate/batch` | Validar hasta 100 EANs |
| POST | `/api/v1/product/match` | Match de un producto |
| POST | `/api/v1/product/match/batch` | Match de hasta 50 productos |

### Ejemplos de Uso

#### Validar un EAN

```bash
curl -X POST http://localhost:8000/api/v1/ean/validate \
  -H "Content-Type: application/json" \
  -d '{"ean": "7790895008085"}'
```

**Response:**
```json
{
  "ean_original": "7790895008085",
  "ean_normalized": "7790895008085",
  "is_valid": true,
  "validation_type": "EAN-13",
  "error_message": null
}
```

#### Validar múltiples EANs

```bash
curl -X POST http://localhost:8000/api/v1/ean/validate/batch \
  -H "Content-Type: application/json" \
  -d '{"eans": ["7790895008085", "7791913005604", "invalid"]}'
```

**Response:**
```json
{
  "results": [...],
  "total": 3,
  "valid_count": 2,
  "invalid_count": 1
}
```

#### Match de Producto

```bash
curl -X POST http://localhost:8000/api/v1/product/match \
  -H "Content-Type: application/json" \
  -d '{
    "product_name": "coca cola 2.25l",
    "brand": "coca cola",
    "top_k": 3
  }'
```

**Response:**
```json
{
  "query": "coca cola 2.25l",
  "matches": [
    {
      "product_name": "Gaseosa Coca Cola 1.5 Litros",
      "confidence": 86.67,
      "match_type": "fuzzy"
    }
  ],
  "best_match": {
    "product_name": "Gaseosa Coca Cola 1.5 Litros",
    "confidence": 86.67
  },
  "has_match": true
}
```

### Integración con TypeScript

```typescript
// Validar EAN antes de guardar
const response = await fetch('http://api-moderation.deyappa.com/api/v1/ean/validate', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ ean: '7790895008085' }),
});
const result = await response.json();

if (result.is_valid) {
  item.ean = result.ean_normalized; // Usar EAN normalizado
}

// Match de producto como fallback de Vertex AI
const matchResponse = await fetch('http://api-moderation.deyappa.com/api/v1/product/match', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    product_name: item.name,
    brand: item.brand,
    ean: item.ean,
  }),
});
const matchResult = await matchResponse.json();

if (matchResult.has_match && matchResult.best_match.confidence >= 70) {
  item.matched_product = matchResult.best_match.product_name;
}
```

### Casos de Uso Recomendados

| Endpoint | Caso de Uso | Latencia |
|----------|-------------|----------|
| `/ean/validate` | Validar EAN antes de guardar | < 10ms |
| `/ean/validate/batch` | Importación masiva | < 100ms |
| `/product/match` | Fallback de Vertex AI | 50-100ms |
| `/product/match/batch` | Pre-validación de tickets | < 500ms |

### API vs Pipeline Batch

| Aspecto | API REST | Pipeline CLI |
|---------|----------|--------------|
| Latencia | < 100ms | 1-5 minutos |
| Matching | Fuzzy (básico) | Embeddings + FAISS |
| Escala | 1-50 items/request | Miles de items |
| Uso | Real-time, integración | Procesamiento diario |

> **Nota:** La API usa matching básico (fuzzy) para baja latencia. Para matching avanzado con embeddings, usar el pipeline batch.

---

## 👷 Flujo Completo de Moderación

Este es el flujo que deben seguir los moderadores para procesar tickets de un día:

### Paso 1: Procesar Tickets (Dry-Run)

```bash
# Ejecutar el pipeline sin escribir en DynamoDB
poetry run python -m src.cli process-day 2026-01-18 --dryrun
```

Esto genera los archivos Excel en `output/2026_01_18/`:
- `export_final_2026_01_18.xlsx` - Todos los tickets
- `export_status_2026_01_18.xlsx` - Resumen de estados
- `bill_duplicated_2026_01_18.xlsx` - Duplicados detectados

### Paso 2: Revisar en Streamlit

```bash
# Iniciar el dashboard
poetry run streamlit run streamlit_app.py
```

En el dashboard, seleccionar **Modo Local** y revisar:

1. **📊 Dashboard** - Ver resumen general
2. **❌ Sin Match** - Asignar productos manualmente a tickets sin match
3. **👥 Duplicados** - Confirmar o rechazar duplicados detectados
4. **🏷️ EANs Inválidos** - Corregir EANs erróneos
5. **👤 Análisis Usuario** - Revisar historial de usuarios sospechosos
6. **🚨 Detección Fraude** - Identificar patrones de fraude

> ⚠️ **Importante**: Las correcciones se guardan en los archivos Excel.

### Paso 3: Aprobar Batch

Cuando la revisión esté completa, aprobar los tickets para que los usuarios reciban cashback.

**Opción A: Desde Streamlit (Recomendado)**

1. Ir a la página **📋 Aprobar Batch**
2. Revisar el preview de tickets
3. Confirmar el checkbox de revisión
4. Hacer clic en **🚀 Aprobar Batch**

**Opción B: Desde CLI**

```bash
# Preview primero
poetry run python -m src.cli approve-batch 2026-01-18 --dryrun

# Si todo está bien, aprobar
poetry run python -m src.cli approve-batch 2026-01-18 --from-local
```

### Diagrama del Flujo

```
┌─────────────────────────────────────────────────────────────────┐
│  1. process-day --dryrun                                        │
│     └── Genera Excel en output/                                 │
└─────────────────────────────────────────────────────────────────┘
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  2. streamlit run streamlit_app.py (Modo Local)                 │
│     ├── Revisar tickets sin match                               │
│     ├── Validar duplicados                                      │
│     ├── Corregir EANs                                           │
│     └── Guardar correcciones en Excel                           │
└─────────────────────────────────────────────────────────────────┘
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  3. Aprobar Batch (Streamlit o CLI)                             │
│     ├── Lee export_final.xlsx con correcciones                  │
│     ├── Actualiza bills-table con status                        │
│     └── Usuarios reciben cashback ✅                             │
└─────────────────────────────────────────────────────────────────┘
```

### Flujo Alternativo: Modo Remoto (Producción)

Para procesar directamente en DynamoDB sin dry-run:

```bash
# Paso 1: Procesar y guardar en DynamoDB
poetry run python -m src.cli process-day 2026-01-18

# Paso 2: Revisar en Streamlit (Modo Remoto)
poetry run streamlit run streamlit_app.py
# Seleccionar "Modo Remoto" en el sidebar

# Paso 3: Aprobar desde DynamoDB
poetry run python -m src.cli approve-batch 2026-01-18 --from-dynamo
```

---

## 🏗️ Arquitectura

### Arquitectura 100% Serverless

```
┌─────────────────────────────────────────────────────────────────┐
│ CLIENTES                                                         │
│                                                                   │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐  │
│  │ CLI (Batch)     │  │ API REST        │  │ Streamlit       │  │
│  │ process-day     │  │ /api/v1/ean/*   │  │ Dashboard       │  │
│  │ approve-batch   │  │ /api/v1/product │  │ Revisión manual │  │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘  │
└───────────┼────────────────────┼────────────────────┼───────────┘
            │                    │                    │
            └────────────────────┼────────────────────┘
                                 ↓
┌─────────────────────────────────────────────────────────────────┐
│ SERVICIOS (src/services/)                                        │
│                                                                   │
│   • EANNormalizationService      • ProductMatchingService        │
│   • DuplicateDetectionService    • PromotionService              │
│   • EmbeddingService             • ReportGeneratorService        │
└─────────────────────────────────────────────────────────────────┘
                                 ↓
┌─────────────────────────────────────────────────────────────────┐
│ AWS - DynamoDB                                                   │
│                                                                   │
│   Lectura:                      Escritura:                       │
│   • bills (tickets)             • moderation-results             │
│   • prod_prod (items)           • moderation-audit-log           │
│   • promotions                  • moderation-batch-runs          │
│   • brands                                                       │
└─────────────────────────────────────────────────────────────────┘
                                 ↓
┌─────────────────────────────────────────────────────────────────┐
│ AWS - S3                                                         │
│                                                                   │
│   • deyappa-moderation-assets/  (catálogo, embeddings, models)  │
│   • deyappa-moderation-reports/ (Excel generados)               │
└─────────────────────────────────────────────────────────────────┘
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
│   ├── api/              # API REST (FastAPI)
│   │   ├── __init__.py
│   │   ├── main.py             # FastAPI app, middleware, lifecycle
│   │   ├── dependencies.py     # Dependency injection
│   │   ├── routers/            # Endpoints por dominio
│   │   │   ├── ean.py          # /api/v1/ean/*
│   │   │   ├── product.py      # /api/v1/product/*
│   │   │   └── health.py       # /api/v1/health
│   │   └── schemas/            # Pydantic request/response
│   │       ├── ean.py
│   │       ├── product.py
│   │       └── common.py
│   │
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
# Con Poetry - instala todo incluyendo dev dependencies
poetry install

# O agregar herramientas de dev manualmente
poetry add --group dev pytest pytest-cov black isort flake8 mypy ipython
```

### Formatear Código

```bash
# Formatear con black
poetry run black src/ tests/

# Ordenar imports con isort
poetry run isort src/ tests/
```

### Verificar Código

```bash
# Lint con flake8
poetry run flake8 src/ tests/

# Type checking con mypy
poetry run mypy src/
```

### Actualizar Código

```bash
# Descargar últimos cambios
git pull

# Sincronizar dependencias con el lock actualizado
poetry install
```

### Trabajar en Nueva Feature

```bash
# Crear nueva rama
git checkout -b feature/mi-feature

# Hacer cambios...
# Probar localmente
poetry run python -m src.cli process-day --date 2026-01-15

# Formatear código
poetry run black src/
poetry run isort src/

# Commit
git add .
git commit -m "Add: descripción de cambios"

# Push
git push origin feature/mi-feature
```

---

## 📦 Gestión de Dependencias

Este proyecto usa **Poetry** para gestión de dependencias. Es importante entender cómo funciona para mantener el proyecto estable.

### Comandos Poetry Útiles

| Comando | Descripción |
|---------|-------------|
| `poetry install` | Crea o sincroniza el venv con las dependencias del lock |
| `poetry add <paquete>` | Agrega una nueva dependencia |
| `poetry add --group dev <paquete>` | Agrega dependencia de desarrollo |
| `poetry remove <paquete>` | Elimina una dependencia |
| `poetry update` | Actualiza todas las dependencias |
| `poetry run <comando>` | Ejecuta comando en el venv correcto |
| `poetry env list` | Lista entornos virtuales |
| `poetry env info` | Info del entorno actual |
| `poetry env remove python` | Borra el venv (para reinstalar limpio) |

> 💡 **Nota:** `poetry run` **siempre** ejecuta en el venv correcto. No necesitas hacer `source activate` si usas `poetry run`.

### Agregar una Nueva Dependencia

Cuando necesites agregar una librería nueva:

```bash
# 1. Agregar con Poetry (actualiza pyproject.toml y poetry.lock)
poetry add nombre-del-paquete

# 2. IMPORTANTE: Exportar a requirements.txt para el Flujo B
poetry export -f requirements.txt --output requirements.txt --without-hashes

# 3. Commit ambos archivos
git add pyproject.toml poetry.lock requirements.txt
git commit -m "Add: nombre-del-paquete dependency"
```

### Mantener requirements.txt Sincronizado

El archivo `requirements.txt` **debe generarse siempre desde Poetry**. Nunca lo edites manualmente.

```bash
# Cada vez que cambies dependencias, ejecuta:
poetry export -f requirements.txt --output requirements.txt --without-hashes
```

**¿Por qué?** Poetry usa un lockfile (`poetry.lock`) que garantiza versiones exactas. Si editas `requirements.txt` manualmente, puedes romper la compatibilidad entre flujos.

### Estructura de Archivos de Dependencias

```
moderation-api/
├── pyproject.toml      # Definición de dependencias (fuente de verdad)
├── poetry.lock         # Versiones exactas resueltas por Poetry
└── requirements.txt    # Exportado de Poetry para compatibilidad pip
```

| Archivo | Editar manualmente | Propósito |
|---------|-------------------|-----------|
| `pyproject.toml` | ✅ Sí (o vía `poetry add`) | Define qué dependencias necesitas |
| `poetry.lock` | ❌ No | Poetry lo genera automáticamente |
| `requirements.txt` | ❌ No | Exportado para usuarios de pip |

### Resolver Problemas de Dependencias

```bash
# Si hay conflictos, borrar lock y regenerar
rm poetry.lock
poetry lock
poetry install

# Si el venv está corrupto, recrearlo
poetry env remove python
poetry install
```

---

## 🧪 Testing

### Ejecutar Tests

```bash
# Con Poetry (recomendado)
poetry run pytest tests/ -v

# Tests con coverage
poetry run pytest tests/ -v --cov=src --cov-report=html

# Test específico
poetry run pytest tests/test_ean_normalization.py -v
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
# Shell interactivo con Poetry
poetry run ipython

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

**Error: "No module named 'boto3'" o "No module named 'typer'"**
```bash
# Opción A: Con Poetry (recomendado)
poetry install
poetry run python -m src.cli info

# Opción B: Con venv tradicional
source .venv/bin/activate  # Asegúrate de activar el venv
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
poetry run python -m src.cli process-day --date 2026-01-15
```

### Crashes y Segfaults en macOS (FAISS/Embeddings)

Si experimentas crashes, segfaults o el proceso se cuelga al usar FAISS o sentence-transformers en macOS, es debido a conflictos entre librerías de threading (OpenMP, BLAS, Accelerate).

**Síntomas:**
- El proceso se cuelga sin mensaje de error
- `Segmentation fault: 11`
- Crashes aleatorios durante el matching de productos

**Solución automática (ya implementada):**

El CLI (`src/cli.py`) configura automáticamente los threads a 1 al inicio:

```python
# Ya está en cli.py - no necesitas hacer nada
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")  # macOS Accelerate
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")
```

**Solución manual (si usas scripts propios):**

```bash
# Antes de ejecutar cualquier script que use embeddings/FAISS:
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1
export NUMEXPR_NUM_THREADS=1

python mi_script.py
```

**¿Por qué pasa esto?**

En macOS, cuando usas embeddings + numpy + torch + FAISS, se mezclan múltiples runtimes de threading:
- OpenMP (libomp)
- BLAS (Accelerate de Apple / OpenBLAS / MKL)
- Threads internos de FAISS / numpy / torch

Con más de 1 thread pueden ocurrir race conditions, deadlocks o segfaults. Forzando `THREADS=1` se elimina la paralelización y se estabiliza el proceso.

**Nota sobre performance:**
- Para un pipeline CLI batch, la estabilidad es más importante que la velocidad
- El cuello de botella real suele ser I/O (DynamoDB, S3), no CPU
- Una vez estable, puedes experimentar subiendo a 2-4 threads

### Embeddings: Dimension Mismatch

Si ves errores como "dimension mismatch" o el matching semántico no funciona:

**Causa:** El modelo de embeddings debe coincidir con el que se usó para generar el catálogo.

**Catálogo actual:** Generado con `paraphrase-multilingual-mpnet-base-v2` (768 dimensiones)

**Verificar en los logs:**
```
✅ Modelo de embeddings cargado: paraphrase-multilingual-mpnet-base-v2 (dim=768)
✅ Índice FAISS construido: X productos, dim=768
```

Si las dimensiones no coinciden (ej: modelo=384, catálogo=768), el matching fallará silenciosamente.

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
# Quick start con Poetry (recomendado)
git clone https://github.com/deyappa/moderation-api.git
cd moderation-api
poetry install
cp .env.example .env
nano .env  # Agregar credenciales AWS
poetry run python -m src.cli process-day
```
