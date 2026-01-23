# 🚀 Quick Start - Moderation API

Guía rápida para moderadores: configura y usa el sistema en **5 minutos**.

---

## 📋 Pre-requisitos

- ✅ Python 3.11+ instalado ([Descargar Python](https://www.python.org/downloads/))
- ✅ Credenciales AWS (Access Key + Secret Key)
- ✅ Git instalado

---

## 🎯 Setup Inicial (Solo 1 vez)

### 1. Clonar el repositorio

```bash
git clone https://github.com/deyappa/moderation-api.git
cd moderation-api
```

### 2. Instalar dependencias

**Opción A: Con Poetry (Recomendado) ⭐**

```bash
# Poetry instala todo automáticamente (crea el venv por vos)
poetry install
```

**Opción B: Con pip (Legacy)**

```bash
# Crear entorno virtual
python -m venv .venv

# Activar entorno virtual
# En Mac/Linux:
source .venv/bin/activate

# En Windows:
.venv\Scripts\activate

# Instalar dependencias
pip install -r requirements.txt
```

Esto tomará ~2 minutos la primera vez.

**Nota:** Si usas pip, verás `(.venv)` al inicio de tu terminal cuando esté activado.

### 4. Configurar credenciales AWS

```bash
# Copiar archivo de ejemplo
cp .env.example .env

# Editar con tus credenciales
# En Mac/Linux:
nano .env

# En Windows:
notepad .env
```

**Cambiar estas líneas:**

```bash
AWS_ACCESS_KEY_ID=AKIA...tu_access_key_real_aqui
AWS_SECRET_ACCESS_KEY=abc123...tu_secret_key_real_aqui
```

**Guardar y cerrar** (Ctrl+X en nano, luego Y, luego Enter).

### 5. Verificar que funciona

```bash
# Con Poetry (recomendado)
poetry run python -m src.cli info

# O con pip (si activaste el venv)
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
│ S3 Assets Bucket     │ deyappa-modera... │
└──────────────────────┴───────────────────┘
```

✅ **¡Listo!** Ya está configurado.

---

## 🎬 Uso Diario

### Antes de cada sesión

**Con Poetry (no necesitas activar nada):**
```bash
cd moderation-api
poetry run python -m src.cli process-day
```

**Con pip (debes activar el venv):**
```bash
cd moderation-api
source .venv/bin/activate  # Mac/Linux
# .venv\Scripts\activate   # Windows
python -m src.cli process-day
```

### Comandos Principales

Los ejemplos usan `poetry run`. Si usas pip con venv activado, omite `poetry run`.

#### 1. Procesar tickets del día anterior

```bash
poetry run python -m src.cli process-day
```

Esto:
- Carga tickets de DynamoDB
- Detecta duplicados
- Normaliza EANs
- Hace matching de productos
- Aplica promociones
- Genera 5 reportes Excel en `output/`
- Sube reportes a S3

**Tiempo estimado:** 2-5 minutos (depende de cantidad de tickets).

#### 2. Procesar fecha específica

```bash
python -m src.cli process-day 2026-01-15
```

#### 3. Modo seguro (recomendado para producción)

```bash
# DRY-RUN: Solo lee, no escribe nada (100% seguro)
python -m src.cli process-day 2026-01-15 --dryrun

# SAFE: Guarda en moderation-* pero NO toca bills
python -m src.cli process-day 2026-01-15 --safe
```

#### 4. Procesar más rápido (omitir pasos)

```bash
# Omitir detección de duplicados
python -m src.cli process-day 2026-01-15 --skip-duplicates

# Usar matching básico (sin IA, más rápido)
python -m src.cli process-day 2026-01-15 --basic

# Combinar: dry-run + básico + sin duplicados (más rápido para testing)
python -m src.cli process-day 2026-01-15 --dryrun --basic --skip-duplicates
```

#### 4. Ver configuración

```bash
python -m src.cli info
```

---

## 📁 ¿Dónde están los reportes?

Después de ejecutar `process-day`, encontrarás los archivos aquí:

```
moderation-api/
└── output/
    └── 2026_01_19/           ← Fecha que procesaste
        ├── export_final_2026_01_19.xlsx
        ├── ean_promos_2026_01_19.xlsx
        ├── export_status_2026_01_19.xlsx
        ├── promotion_applied_2026_01_19.xlsx
        └── bill_duplicated_2026_01_19.xlsx
```

**También se suben automáticamente a S3:**
`s3://deyappa-moderation-reports/reports/2026-01-19/`

---

## 🐛 Problemas Comunes

### Error: "python: command not found"

**Solución:** Instala Python 3.11+
- Mac: `brew install python@3.11`
- Windows: [Descargar instalador](https://www.python.org/downloads/)

### Error: "No module named 'boto3'"

**Solución:** Olvidaste activar el entorno virtual.

```bash
source .venv/bin/activate  # Mac/Linux
.venv\Scripts\activate     # Windows
```

### Error: "AWS credentials not found"

**Solución:** Edita `.env` con credenciales válidas:

```bash
nano .env  # Mac/Linux
notepad .env  # Windows
```

Asegúrate de que las líneas de AWS_ACCESS_KEY_ID y AWS_SECRET_ACCESS_KEY tengan valores reales (sin comillas).

### Error: "No tickets found for date"

**Problema:** No hay datos en DynamoDB para esa fecha.

**Solución:** Prueba con otra fecha donde sepas que hay tickets:

```bash
poetry run python -m src.cli process-day 2026-01-18
```

### Crash o Segfault en macOS (FAISS/Embeddings)

**Síntomas:**
- El proceso se cuelga sin mensaje de error
- `Segmentation fault: 11`
- Crashes aleatorios durante el matching de productos

**Causa:** Conflictos entre librerías de threading (OpenMP, BLAS, Accelerate) en macOS.

**Solución:** El CLI ya configura threads automáticamente, pero si usas scripts propios:

```bash
# Agregar antes de ejecutar
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1

# Luego ejecutar
poetry run python mi_script.py
```

**Nota:** El CLI (`src/cli.py`) ya hace esto automáticamente. Solo necesitas los exports si escribís scripts propios que usen embeddings/FAISS.

---

## 💡 Tips

### Para cerrar la sesión

```bash
# Desactivar entorno virtual
deactivate
```

### Para actualizar el código

```bash
# Asegúrate de estar en la carpeta del proyecto
cd moderation-api

# Descargar últimos cambios
git pull

# Actualizar dependencias
# Con Poetry (recomendado):
poetry install

# Con pip:
source .venv/bin/activate
pip install -r requirements.txt
```

### Ver ayuda de comandos

```bash
poetry run python -m src.cli --help
poetry run python -m src.cli process-day --help
```

---

## 🆘 ¿Necesitas ayuda?

1. Revisa este documento completo
2. Lee [EXAMPLES.md](EXAMPLES.md) para ejemplos avanzados
3. Contacta al equipo de desarrollo

---

## 🎓 ¿Qué pasa si...?

**¿Cierro la terminal?**
- Los archivos de output quedan guardados
- Cuando vuelvas, recuerda activar el entorno: `source .venv/bin/activate`

**¿Reinicio mi computadora?**
- Todo queda configurado
- Solo activa el entorno nuevamente cuando vuelvas a usar

**¿Borro la carpeta `output/`?**
- No pasa nada, se volverá a crear cuando ejecutes `process-day`
- Los reportes siguen en S3

**¿Pierdo las credenciales de AWS?**
- Contacta al equipo para que te pasen nuevas credenciales
- Edita `.env` con las nuevas credenciales

---

## 🖥️ Comandos Avanzados de la Terminal

### Comandos Disponibles

#### 1. `process-day` - Procesar Tickets (Principal)

Ya viste este comando arriba. Aquí están todas sus opciones:

```bash
# Fecha como primer argumento (sin --date)
python -m src.cli process-day 2026-01-15

# Opciones de seguridad
python -m src.cli process-day 2026-01-15 --dryrun  # Solo lee, no escribe nada
python -m src.cli process-day 2026-01-15 --safe    # Guarda en moderation-* pero NO toca bills

# Opciones de procesamiento
python -m src.cli process-day 2026-01-15 --basic           # Matching básico (sin IA)
python -m src.cli process-day 2026-01-15 --skip-duplicates # Omitir duplicados
python -m src.cli process-day 2026-01-15 --skip-eans       # Omitir EANs
python -m src.cli process-day 2026-01-15 --no-download     # No descargar reportes

# Combinar opciones (ejemplo: prueba rápida y segura)
python -m src.cli process-day 2026-01-15 --dryrun --basic --skip-duplicates
```

**¿Qué hace `--basic`?**
- Por defecto, usa inteligencia artificial (embeddings + FAISS) para hacer matching
- Con `--basic`, usa solo comparación simple (más rápido para testing)

#### 2. `download-reports` - Descargar Reportes

Si ya procesaste tickets en otra sesión, puedes solo descargar los reportes:

```bash
# Descargar reportes del día anterior
python -m src.cli download-reports

# Descargar reportes de fecha específica
python -m src.cli download-reports --date 2026-01-18

# Descargar en otra carpeta
python -m src.cli download-reports --date 2026-01-18 --output ~/Desktop/reportes
```

#### 3. `info` - Ver Configuración

Verifica que todo esté configurado correctamente:

```bash
python -m src.cli info
```

Muestra:
- Región de AWS
- Tablas de DynamoDB
- Buckets de S3
- CUIT de Buenos Días

#### 4. `preload-cache` - Pre-cargar Archivos

Pre-descarga todos los archivos desde S3 antes de procesar (opcional):

```bash
python -m src.cli preload-cache
```

**¿Para qué sirve?**
- El primer `process-day` puede tardar más porque descarga archivos
- `preload-cache` los descarga todos de una vez antes
- Los siguientes `process-day` serán más rápidos

#### 5. `cache-info` - Ver Cache

Ve qué archivos están descargados:

```bash
python -m src.cli cache-info
```

Muestra tabla con:
- Qué archivos están en memoria
- Qué archivos están en disco
- Cuántas filas tiene cada archivo

#### 6. `test-matching` - Probar Matching con IA

Prueba cómo funciona el matching semántico con inteligencia artificial:

```bash
# Buscar un producto
python -m src.cli test-matching "coca cola 2 litros"

# Ejemplo
python -m src.cli test-matching "leche entera la serenisima"
```

**¿Para qué sirve?**
- Ver cómo funciona la inteligencia artificial
- Probar búsquedas antes de procesar tickets
- Verificar que el modelo esté funcionando

**Output esperado:**
```
🔍 Buscando: "coca cola 2 litros"

📥 Cargando modelo de embeddings...
✅ Modelo de embeddings cargado

🧠 Buscando en catálogo con embeddings...

✅ Match encontrado:

Producto:   Coca Cola Sabor Original 2L
Marca:      Coca-Cola
EAN:        7790895001628
Confianza:  92%
Método:     embedding_faiss
```

#### 7. Dashboard Web - Revisión Manual (NUEVO)

Abre una interfaz web amigable para revisar casos problemáticos:

```bash
poetry run streamlit run streamlit_app.py
```

**Se abrirá automáticamente en tu navegador:** `http://localhost:8501`

**Funcionalidades:**
- 📊 Ver estadísticas del día
- ❌ Revisar tickets sin productos matched
- 🏷️ Corregir EANs inválidos manualmente
- 👥 Validar/rechazar duplicados
- 🔎 Buscar productos en catálogo con IA

**Cómo usar:**
1. Ejecuta el comando
2. Espera a que se abra el navegador
3. Selecciona la fecha en el sidebar
4. Navega entre las secciones
5. Haz clic en "Cargar Catálogo" si quieres usar la búsqueda
6. Para cerrar, presiona Ctrl+C en la terminal

---

## 📊 Workflow Recomendado

### Primera Vez (Setup)

```bash
# 1. Ver que la configuración esté bien
poetry run python -m src.cli info

# 2. Pre-cargar archivos (opcional)
poetry run python -m src.cli preload-cache

# 3. Procesar tickets
poetry run python -m src.cli process-day
```

### Uso Diario

```bash
# Procesar día anterior (Poetry se encarga del venv)
poetry run python -m src.cli process-day

# Ver reportes en: output/YYYY_MM_DD/

# Abrir dashboard para revisar casos manualmente (opcional)
poetry run streamlit run streamlit_app.py
```

### Si Algo Falla

```bash
# Verificar configuración
poetry run python -m src.cli info

# Ver estado del cache
poetry run python -m src.cli cache-info

# Intentar con matching básico
poetry run python -m src.cli process-day --basic
```

---

## 🎨 Dashboard de Revisión Manual (Streamlit)

Interfaz web amigable para revisar casos problemáticos.

### Iniciar Dashboard

```bash
# Con Poetry (recomendado)
poetry run streamlit run streamlit_app.py

# Con pip (primero activar venv)
source .venv/bin/activate  # Mac/Linux
streamlit run streamlit_app.py

# Se abre automáticamente en: http://localhost:8501
```

### Detener Dashboard

Presiona **Ctrl+C** en la terminal.

---

## 🧭 Secciones del Dashboard

### 1. 📊 Vista General (Dashboard Principal)

**Qué muestra:**
- Total de tickets procesados
- Tickets únicos vs duplicados
- EANs normalizados
- Productos matched
- **Casos pendientes** de revisión manual

**Cómo usar:**
1. Selecciona la fecha en el sidebar izquierdo
2. Las métricas se actualizan automáticamente
3. Revisa los contadores de casos pendientes

---

### 2. ❌ Tickets Sin Match

**Para qué sirve:** Asignar productos a tickets que no se pudieron matchear automáticamente.

**Paso a paso:**
1. Ve a la sección "❌ Sin Match" en el sidebar
2. Revisa cada ticket (haz clic para expandir)
3. Verás:
   - Nombre del producto
   - EAN (si tiene)
   - Precio
4. Haz clic en "🔍 Buscar en Catálogo"
5. Ajusta el término de búsqueda si es necesario
6. Haz clic en "Buscar"
7. Revisa los resultados ordenados por confianza:
   - 🟢 **Verde (>=80%)**: Match muy probable
   - 🟡 **Amarillo (60-79%)**: Match probable, revisar
   - 🔴 **Rojo (<60%)**: Revisar con cuidado
8. Haz clic en "✅ Asignar" en el producto correcto

**Ejemplo:**

```
Ticket #12345 - LECHE ENTERA SERENISIMA

┌─ Información ──────────────────────────
│ Nombre: LECHE ENTERA SERENISIMA
│ EAN: 7790315001234
│ Precio: $850.00
└────────────────────────────────────────

🔍 Buscar en Catálogo

Resultados:
1. Leche Entera La Serenísima 1L - 92% ✅ Asignar
2. Leche Parcialmente Descremada La Serenísima 1L - 78%
3. Leche en Polvo La Serenísima 400g - 65%
```

---

### 3. 🏷️ EANs Inválidos

**Para qué sirve:** Corregir EANs que no pasaron la validación GS1.

**Paso a paso:**
1. Ve a "🏷️ EANs Inválidos"
2. Verás tabla con:
   - Ticket ID
   - EAN Original (incorrecto)
   - Campo para EAN Corregido
3. Ingresa el EAN correcto en el campo
4. Haz clic en "💾 Guardar"
5. El sistema valida automáticamente (GS1)
6. Si es válido: ✅ Guardado
7. Si es inválido: ⚠️ Advertencia

**Ejemplo:**

```
Ticket        EAN Original      EAN Corregido     Acción
─────────────────────────────────────────────────────────
#12345        077903100827      7790310082737     💾 Guardar
#12346        invalid123        [ingresa aquí]    💾 Guardar
```

---

### 4. 👥 Validación de Duplicados

**Para qué sirve:** Confirmar o rechazar tickets marcados como posibles duplicados.

**Paso a paso:**
1. Ve a "👥 Duplicados"
2. Revisa cada par de tickets (haz clic para expandir)
3. Compara lado a lado:
   - **Ticket Original** (izquierda)
   - **Ticket Duplicado** (derecha)
4. Revisa:
   - CUIT (¿es el mismo?)
   - Total (¿es exacto o similar?)
   - Razón de detección
5. Decide:
   - **✅ Confirmar Duplicado**: Si efectivamente es duplicado real
   - **❌ No es Duplicado**: Si es falso positivo
   - **⏭️ Omitir**: Si necesitas más información

**Ejemplo:**

```
┌─ Ticket Original ──────────┬─ Ticket Duplicado ──────┐
│ ID: #12345                 │ ID: #12346              │
│ CUIT: 20-12345678-9        │ CUIT: 20-12345678-9     │
│ Total: $5,420.00           │ Total: $5,420.00        │
└────────────────────────────┴─────────────────────────┘

Razón: Mismos productos, mismo total, mismo CUIT
Confianza: 95%

[✅ Confirmar Duplicado]  [❌ No es Duplicado]  [⏭️ Omitir]
```

**La acción se guarda en:**
- `moderation-audit-log` (trazabilidad completa)
- Se actualiza el estado del ticket

---

### 5. 🔎 Búsqueda en Catálogo

**Para qué sirve:** Buscar cualquier producto usando IA (embeddings).

**IMPORTANTE:** Antes de usar, haz clic en "📥 Cargar Catálogo" en el sidebar (solo 1 vez por sesión).

**Paso a paso:**
1. Ve a "🔎 Búsqueda en Catálogo"
2. En el sidebar, haz clic en "📥 Cargar Catálogo"
   - Espera ~30 segundos (solo la primera vez)
   - Verás: ✅ Catálogo y modelo cargados
3. En el campo de búsqueda, ingresa el producto:
   - ✅ Bueno: "leche entera la serenisima 1 litro"
   - ✅ Bueno: "coca cola sabor original 2L"
   - ❌ Malo: "lche ser" (muy corto)
4. Ajusta número de resultados (1-20)
5. Haz clic en "🔍 Buscar"
6. Revisa resultados en tabla:
   - Producto
   - Marca
   - EAN
   - Product ID
   - Confianza (%)
   - Score

**Interpretación de resultados:**
- **Confianza >= 80%**: Match excelente, casi seguro
- **Confianza 60-79%**: Match bueno, verificar
- **Confianza < 60%**: Match dudoso, revisar con cuidado

**Consejos de búsqueda:**
- Usa nombres completos y descriptivos
- Incluye marca cuando sea posible
- Evita abreviaturas raras
- El modelo entiende sinónimos (ej: "gaseosa" = "bebida")
- Funciona en español e inglés

**Ejemplo:**

```
Búsqueda: "coca cola 2 litros"

Resultados (5):

#  Producto                          Marca      EAN            Confianza
─────────────────────────────────────────────────────────────────────────
1  Coca Cola Sabor Original 2L       Coca-Cola  7790895001628  92%  🟢
2  Coca Cola Zero 2L                 Coca-Cola  7790895002335  87%  🟢
3  Coca Cola Light 2L                Coca-Cola  7790895003042  85%  🟢
4  Pepsi Cola 2L                     PepsiCo    7790310081234  72%  🟡
5  Sprite Lima Limón 2L              Coca-Cola  7790895004759  68%  🟡
```

---

## ⚙️ Configuración del Dashboard

### Sidebar (Barra Lateral)

**Selector de Fecha:**
- Cambia la fecha de tickets a revisar
- Por defecto: día anterior
- Máximo: fecha de hoy

**Botón "📥 Cargar Catálogo":**
- Pre-carga el modelo de IA y catálogo de productos
- **Necesario para:**
  - Búsqueda en catálogo
  - Búsqueda en tickets sin match
- Solo hacerlo **1 vez por sesión**
- Tarda ~30 segundos la primera vez
- Siguientes veces: ~10 segundos (usa cache)

**Info de Configuración (expandible):**
- Environment (development/production)
- Región de AWS
- Buckets de S3

---

## 🎯 Workflow de Revisión

### Sesión Típica de Moderación

**1. Iniciar Dashboard**
```bash
# Con Poetry
poetry run streamlit run streamlit_app.py

# Con pip
source .venv/bin/activate && streamlit run streamlit_app.py
```

**2. Preparar Workspace**
- Selecciona fecha en sidebar
- Haz clic en "📥 Cargar Catálogo" (espera confirmación verde)

**3. Ver Dashboard Principal**
- Revisa cuántos casos hay pendientes
- Prioriza por impacto:
  - 🔴 Alto: Sin Match (sin cashback = sin ingreso)
  - 🟡 Medio: EANs Inválidos (datos incorrectos)
  - 🟢 Bajo: Duplicados (prevención fraude)

**4. Revisar Casos**

**Opción A - Revisión Completa (recomendada):**
```
30 min → Tickets Sin Match
15 min → EANs Inválidos
15 min → Duplicados
────────────────────────
60 min total
```

**Opción B - Revisión Rápida:**
```
20 min → Solo tickets Sin Match (más críticos)
```

**5. Guardar y Cerrar**
- Todas las acciones se guardan automáticamente
- Puedes cerrar y volver más tarde
- Presiona Ctrl+C en terminal para cerrar

---

## 🐛 Problemas Comunes del Dashboard

### Error: "ModuleNotFoundError: No module named 'streamlit'"

**Problema:** Streamlit no está instalado o el venv no está activo.

**Solución:**
```bash
# Con Poetry (reinstala todo)
poetry install

# Con pip (activar venv primero)
source .venv/bin/activate
pip install -r requirements.txt
```

---

### El navegador no se abre automáticamente

**Solución:**
1. Busca en la terminal esta línea:
   ```
   Local URL: http://localhost:8501
   ```
2. Copia la URL
3. Ábrela manualmente en tu navegador (Chrome, Firefox, Safari, etc.)

---

### Error: "Address already in use"

**Problema:** Ya hay otro Streamlit corriendo en el puerto 8501.

**Solución Opción 1 (Recomendada):**
```bash
# Cerrar la otra instancia
# Ve a la terminal donde está corriendo
# Presiona Ctrl+C
```

**Solución Opción 2:**
```bash
# Usar otro puerto
streamlit run streamlit_app.py --server.port 8502

# Se abrirá en: http://localhost:8502
```

---

### "No se encontraron casos para revisar" en todas las secciones

**Problema:** No hay casos problemáticos para esa fecha.

**Posibles causas:**
1. No procesaste tickets para esa fecha
2. Todos los tickets se procesaron correctamente
3. Fecha incorrecta

**Solución:**
```bash
# Primero procesa tickets para esa fecha
python -m src.cli process-day --date 2026-01-18

# Luego abre el dashboard
streamlit run streamlit_app.py
```

---

### El catálogo tarda mucho en cargar (>2 minutos)

**Normal:**
- Primera vez: 30-60 segundos (descarga desde S3)
- Siguientes veces: 5-10 segundos (usa cache local)

**Si tarda más de 2 minutos:**

**Solución 1:**
```bash
# Pre-cargar antes usando CLI
poetry run python -m src.cli preload-cache

# Luego abrir dashboard
poetry run streamlit run streamlit_app.py
```

**Solución 2:**
```bash
# Verificar configuración AWS
poetry run python -m src.cli info

# Verificar que tengas credenciales válidas en .env
cat .env | grep AWS_ACCESS_KEY_ID
```

**Solución 3:**
- Verifica tu conexión a internet
- AWS S3 requiere buena conexión para descargar archivos grandes (~95 MB)

---

## 💡 Tips y Mejores Prácticas del Dashboard

### Performance

**1. Pre-carga el catálogo al inicio de la sesión**
```bash
# Antes de abrir dashboard
poetry run python -m src.cli preload-cache

# Luego abrir dashboard
poetry run streamlit run streamlit_app.py
```
- Hace todo más rápido
- Solo necesitas hacerlo 1 vez

**2. No cierres el navegador mientras trabajas**
- Streamlit mantiene el estado en memoria
- Puedes navegar entre secciones sin recargar
- Si cierras el navegador, pierdes el estado

**3. Usa filtros de fecha correctamente**
- Solo revisa 1 fecha a la vez
- Cambiar de fecha recarga los datos

---

### Productividad

**1. Prioriza por impacto en el negocio**

| Tipo | Impacto | Por qué |
|------|---------|---------|
| Sin Match | 🔴 Alto | Usuario no recibe cashback = pérdida de ingreso |
| EANs Inválidos | 🟡 Medio | Datos incorrectos = reportes erróneos |
| Duplicados | 🟢 Bajo | Prevención de fraude, pero no urgente |

**2. Usa búsqueda eficiente**

❌ Malo:
- "lche" (muy corto)
- "producto 123" (genérico)
- "coca" (ambiguo)

✅ Bueno:
- "leche entera la serenisima 1 litro"
- "coca cola sabor original 2 litros"
- "galletitas oreo vainilla 118g"

**3. Revisa en bloques de tiempo**

Ejemplo de sesión de 1 hora:
```
09:00 - 09:30  →  Tickets Sin Match (30 casos)
09:30 - 09:45  →  EANs Inválidos (15 casos)
09:45 - 10:00  →  Duplicados (10 casos)
10:00 - 10:15  →  Break
```

---

### Atajos de Teclado

| Atajo | Acción |
|-------|--------|
| Tab | Navegar entre campos |
| Enter | Confirmar búsqueda |
| Esc | Cerrar expandibles |
| Ctrl+C | Cerrar dashboard (en terminal) |
| F5 | Refrescar página |

---

## 🔐 Seguridad y Trazabilidad

### Audit Log

**Cada acción que hagas queda registrada:**
- ✅ Quién hizo la acción (moderador/usuario)
- ✅ Qué hizo (aprobar/rechazar/corregir/asignar)
- ✅ Cuándo lo hizo (timestamp exacto)
- ✅ Qué cambió (valor anterior → nuevo valor)
- ✅ En qué ticket (ticket ID)

**Tabla DynamoDB:** `moderation-audit-log`

**Ejemplo de registro:**
```json
{
  "moderatorId": "moderator_juan",
  "action": "assign_product",
  "entityType": "ticket",
  "entityId": "ticket_12345",
  "previousValue": null,
  "newValue": "product_67890",
  "timestamp": "2026-01-20T10:30:45Z"
}
```

---

### Buenas Prácticas de Seguridad

**Siempre hacer:**
- ✅ Activar entorno virtual antes de usar
- ✅ Verificar credenciales AWS en `.env`
- ✅ Cerrar dashboard cuando termines (Ctrl+C)
- ✅ No compartir credenciales AWS con nadie
- ✅ Revisar casos con cuidado antes de confirmar

**Nunca hacer:**
- ❌ Compartir tu archivo `.env`
- ❌ Dejar dashboard abierto sin supervisión
- ❌ Aprobar duplicados sin revisar
- ❌ Asignar productos sin verificar confianza

---

## 📊 Métricas de Éxito

### Objetivos Típicos por Sesión

| Métrica | Objetivo | Bueno | Excelente |
|---------|----------|-------|-----------|
| Sin Match resueltos | 90%+ | 90-95% | 95%+ |
| EANs corregidos | 80%+ | 80-90% | 90%+ |
| Duplicados validados | 80%+ | 80-90% | 90%+ |
| Confianza promedio | 75%+ | 75-85% | 85%+ |

### Cómo Mejorar

**Para mejorar "Sin Match":**
- Usa búsquedas más descriptivas
- Incluye marca y tamaño del producto
- Pre-carga catálogo antes

**Para mejorar "EANs":**
- Verifica dígitos antes de guardar
- Usa herramientas de validación GS1
- Consulta con el equipo si dudas

**Para mejorar "Duplicados":**
- Revisa todos los campos (CUIT, total, productos)
- No confíes solo en el porcentaje de confianza
- Si dudas, marca como "Omitir" y consulta

---

## 🛡️ Modos de Ejecución Segura

El pipeline tiene **3 modos de ejecución** según el nivel de seguridad que necesites:

### 1️⃣ MODO DRY-RUN (100% Seguro - Solo Lectura) 🔒

**Para:** Primera vez, pruebas, debugging, validación contra producción

```bash
python -m src.cli process-day 2026-01-19 --dryrun
```

**¿Qué hace?**
- ✅ **LEE** datos de DynamoDB (tickets, items, promociones, marcas)
- ✅ **PROCESA** todo localmente (duplicados, EANs, matching, promociones)
- ✅ **GENERA** reportes Excel en carpeta `output/`
- ❌ **NO escribe NADA en DynamoDB** (ninguna tabla)
- ❌ **NO sube NADA a S3**
- ❌ **NO modifica tabla `bills`**

**Resultado:** Archivos Excel en `output/YYYY_MM_DD/` listos para revisar.

**Perfecto para:** Validar que funciona sin modificar absolutamente nada en AWS.

---

### 2️⃣ MODO SAFE (Recomendado para Producción) 🛡️

**Para:** Ejecución diaria donde quieres guardar resultados pero revisar manualmente antes de afectar tickets

```bash
python -m src.cli process-day 2026-01-19 --safe
```

**¿Qué hace?**
- ✅ **LEE** datos de DynamoDB
- ✅ **PROCESA** todo el pipeline
- ✅ **GUARDA** en tablas de moderación:
  - `moderation-results` (resultados del procesamiento)
  - `moderation-audit-log` (trazabilidad)
  - `moderation-batch-runs` (historial de ejecuciones)
- ✅ **SUBE** reportes a S3
- ❌ **NO modifica tabla `bills`** (los tickets quedan intactos)

**Resultado:** Datos guardados para revisión manual en dashboard, tickets NO afectados.

**Perfecto para:** Guardar resultados y luego revisar/aprobar manualmente en el dashboard antes de marcar duplicados.

---

### 3️⃣ MODO COMPLETO (Automático - Usar con Cuidado) ⚠️

**Para:** Automatización total (solo si confías 100% en el sistema)

```bash
python -m src.cli process-day 2026-01-19
```

**¿Qué hace?**
- ✅ Todo del MODO SAFE
- ⚠️ **MODIFICA tabla `bills`** (marca duplicados automáticamente como DUPLICATE)

**⚠️ CUIDADO:** Actualiza tickets SIN revisión manual. Solo usar después de validar extensivamente con DRY-RUN y SAFE.

**Resultado:** Duplicados marcados automáticamente en la tabla de producción.

---

### 📊 Comparación Rápida

| Característica | DRY-RUN 🔒 | SAFE 🛡️ | COMPLETO ⚠️ |
|----------------|-----------|---------|------------|
| Lee de DynamoDB | ✅ | ✅ | ✅ |
| Procesa pipeline | ✅ | ✅ | ✅ |
| Genera reportes | ✅ | ✅ | ✅ |
| Guarda en moderation-* | ❌ | ✅ | ✅ |
| Sube a S3 | ❌ | ✅ | ✅ |
| **Modifica `bills`** | ❌ | ❌ | ⚠️ **SÍ** |
| **Riesgo** | 🟢 Ninguno | 🟢 Bajo | 🟡 Medio |

---

### 🎯 Flujo Recomendado (Primera Vez)

#### Paso 1: Probar con DRY-RUN (matching básico)
```bash
# Primera prueba - matching básico (rápido, sin IA)
poetry run python -m src.cli process-day 2026-01-19 --dryrun --basic

# Revisar reportes generados
ls -lh output/2026_01_19/
```

#### Paso 2: Probar con Embeddings (si funciona el básico)
```bash
# Matching avanzado (con IA) - todavía sin escribir nada
poetry run python -m src.cli process-day 2026-01-19 --dryrun

# Comparar calidad de matching vs básico
```

#### Paso 3: Primera Ejecución Real (SAFE)
```bash
# Modo SAFE - guarda en tablas de moderación pero NO modifica bills
poetry run python -m src.cli process-day 2026-01-19 --safe
```

#### Paso 4: Revisar en Dashboard
```bash
# Abrir dashboard para revisión manual
poetry run streamlit run streamlit_app.py

# Los moderadores revisan y aprueban/rechazan
# El dashboard actualiza bills con las decisiones manuales
```

---

### 🔧 Opciones Adicionales

```bash
# Matching básico (sin embeddings, más rápido)
python -m src.cli process-day 2026-01-19 --safe --basic

# Omitir detección de duplicados
python -m src.cli process-day 2026-01-19 --safe --skip-duplicates

# Sin descargar reportes localmente
python -m src.cli process-day 2026-01-19 --safe --no-download

# Combinar opciones (100% seguro, rápido)
python -m src.cli process-day 2026-01-19 --dryrun --basic --skip-duplicates
```

---

### 📋 Entender los Logs

**DRY-RUN:**
```
🔒 MODO DRY-RUN: Solo procesamiento, SIN escritura
...
✅ Detectados 12 duplicados (8.0%)
🔒 DRY-RUN: NO se guardaron resultados en moderation-results
🔒 DRY-RUN: NO se actualizó la tabla bills
```

**SAFE MODE:**
```
🛡️ MODO SAFE: Guarda en moderation-* pero NO modifica bills
...
✅ Detectados 12 duplicados (8.0%)
✅ Guardados 150 resultados en moderation-results
🛡️ SAFE MODE: NO se actualizó la tabla bills (12 tickets)
```

**MODO COMPLETO:**
```
⚠️ MODO COMPLETO: Escribirá en TODAS las tablas incluyendo bills
...
✅ Detectados 12 duplicados (8.0%)
✅ Guardados 150 resultados en moderation-results
✅ Actualizada tabla bills (12 tickets marcados como duplicados)
```

---

### ⚠️ Qué Tablas se Modifican

**NUNCA se modifican (solo lectura):**
- ✅ `prod_prod` (productos)
- ✅ `promotions` (promociones)
- ✅ `brands` (marcas)

**Se escriben (según el modo):**

| Tabla | DRY-RUN | SAFE | COMPLETO |
|-------|---------|------|----------|
| `moderation-results` | ❌ | ✅ | ✅ |
| `moderation-audit-log` | ❌ | ✅ | ✅ |
| `moderation-batch-runs` | ❌ | ✅ | ✅ |
| **`bills`** ⚠️ | ❌ | ❌ | ⚠️ **SÍ** |

---

## 🚀 Estado del Dashboard

### Funcionalidades Actuales (v0.6.0) - COMPLETO

- ✅ Dashboard principal con estadísticas reales de DynamoDB
- ✅ Revisión de tickets sin match (con consultas reales)
- ✅ Corrección de EANs inválidos (con guardado en DynamoDB)
- ✅ Validación de duplicados (con guardado en DynamoDB)
- ✅ Búsqueda en catálogo con IA (embeddings + FAISS)
- ✅ Pre-carga de modelo y catálogo
- ✅ Interfaz responsive y amigable
- ✅ Integración completa con DynamoDB (consultas + guardado)
- ✅ Audit log completo de todas las acciones
- ✅ **Modos de ejecución segura (DRY-RUN, SAFE, COMPLETO)**

### Próximas Funcionalidades (Opcionales)

- ⏳ Gráficos y visualizaciones avanzadas (charts, trends)
- ⏳ Exportar resultados de revisión a Excel
- ⏳ Historial de acciones por moderador (timeline)
- ⏳ Modo colaborativo (múltiples moderadores simultáneos)
- ⏳ Notificaciones de casos urgentes (alertas)
- ⏳ Dashboard de métricas de moderador (performance)
- ⏳ Autenticación de usuarios (login/roles)

