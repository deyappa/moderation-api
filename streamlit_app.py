"""
Streamlit Dashboard para Revisión de Moderación

Interfaz web para que moderadores revisen y corrijan:
- Tickets sin productos matched
- EANs inválidos o sin match
- Duplicados marcados incorrectamente

Soporta dos modos:
- LOCAL: Lee datos de output/ (para desarrollo/dry-run)
- REMOTO: Lee datos de DynamoDB (producción)
"""
import streamlit as st
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from pathlib import Path
import pandas as pd
import json
import os

from src.config.logger import logger
from src.config.settings import settings
from src.repositories.dynamodb_repository import DynamoDBRepository
from src.repositories.moderation_dynamodb_repository import ModerationDynamoDBRepository
from src.services.embedding_service import EmbeddingService
from src.services.product_matching_advanced import ProductMatchingAdvancedService

# Directorio de salida local
OUTPUT_DIR = Path(__file__).parent / "output"


# Configuración de la página
st.set_page_config(
    page_title="Moderación Deyappa",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded"
)


# =======================
# FUNCIONES MODO LOCAL
# =======================
def get_available_local_dates() -> List[str]:
    """Obtiene fechas disponibles en el directorio output/"""
    dates = []
    if OUTPUT_DIR.exists():
        for folder in OUTPUT_DIR.iterdir():
            if folder.is_dir() and folder.name.replace("_", "-").count("-") == 2:
                # Convertir 2026_01_15 a 2026-01-15
                date_str = folder.name.replace("_", "-")
                dates.append(date_str)
    return sorted(dates, reverse=True)


def load_local_data(date_str: str) -> Dict[str, pd.DataFrame]:
    """
    Carga datos locales desde output/ para una fecha específica

    Args:
        date_str: Fecha en formato YYYY-MM-DD

    Returns:
        Dict con DataFrames: export_final, export_status, bill_duplicated
    """
    folder_name = date_str.replace("-", "_")
    folder_path = OUTPUT_DIR / folder_name

    data = {
        "export_final": pd.DataFrame(),
        "export_status": pd.DataFrame(),
        "bill_duplicated": pd.DataFrame(),
    }

    if not folder_path.exists():
        logger.warning(f"⚠️ No existe carpeta local para {date_str}: {folder_path}")
        return data

    # Cargar cada archivo Excel
    for file in folder_path.glob("*.xlsx"):
        try:
            df = pd.read_excel(file)
            if "export_final" in file.name:
                data["export_final"] = df
            elif "export_status" in file.name:
                data["export_status"] = df
            elif "bill_duplicated" in file.name:
                data["bill_duplicated"] = df
        except Exception as e:
            logger.error(f"❌ Error cargando {file}: {e}")

    return data


# =======================
# FUNCIONES DE ACTUALIZACIÓN LOCAL
# =======================
def update_local_product_match(
    date_str: str,
    original_index: int,
    product_data: Dict
) -> bool:
    """
    Actualiza un producto en export_final con el match manual

    Args:
        date_str: Fecha en formato YYYY-MM-DD
        original_index: Índice de la fila en export_final
        product_data: Dict con product_id, product_name, brand, ean, confidence

    Returns:
        True si se actualizó correctamente
    """
    try:
        folder_name = date_str.replace("-", "_")
        file_path = OUTPUT_DIR / folder_name / f"export_final_{folder_name}.xlsx"

        if not file_path.exists():
            logger.error(f"No existe archivo: {file_path}")
            return False

        df = pd.read_excel(file_path)

        # Encontrar la fila por original_index
        mask = df["original_index"] == original_index
        if not mask.any():
            logger.error(f"No se encontró original_index={original_index}")
            return False

        # Actualizar la fila
        df.loc[mask, "matched"] = True
        df.loc[mask, "product_id"] = product_data.get("product_id")
        df.loc[mask, "matched_name"] = product_data.get("product_name")
        df.loc[mask, "matched_brand"] = product_data.get("brand")
        df.loc[mask, "matched_ean"] = product_data.get("ean")
        df.loc[mask, "match_method"] = "manual_assignment"
        df.loc[mask, "match_confidence"] = product_data.get("confidence", 100)
        df.loc[mask, "match_score"] = 1.0

        # Guardar
        df.to_excel(file_path, index=False)
        logger.info(f"✅ Actualizado export_final: original_index={original_index}")
        return True

    except Exception as e:
        logger.error(f"❌ Error actualizando export_final: {e}")
        return False


def update_local_duplicate_validation(
    date_str: str,
    ticket_id: str,
    action: str,  # 'confirm' or 'reject'
) -> bool:
    """
    Actualiza un duplicado en bill_duplicated y export_status

    Args:
        date_str: Fecha en formato YYYY-MM-DD
        ticket_id: ID del ticket
        action: 'confirm' para confirmar duplicado, 'reject' para falso positivo

    Returns:
        True si se actualizó correctamente
    """
    try:
        folder_name = date_str.replace("-", "_")
        dup_path = OUTPUT_DIR / folder_name / f"bill_duplicated_{folder_name}.xlsx"
        status_path = OUTPUT_DIR / folder_name / f"export_status_{folder_name}.xlsx"

        # Actualizar bill_duplicated
        if dup_path.exists():
            df_dup = pd.read_excel(dup_path)
            mask = df_dup["ticketId"] == ticket_id

            if action == "reject":
                # Eliminar de duplicados (falso positivo)
                df_dup = df_dup[~mask]
                df_dup.to_excel(dup_path, index=False)
                logger.info(f"✅ Eliminado de bill_duplicated: {ticket_id}")
            else:
                # Confirmar: agregar columna de validación
                df_dup.loc[mask, "validado"] = True
                df_dup.loc[mask, "validado_por"] = "streamlit_user"
                df_dup.to_excel(dup_path, index=False)
                logger.info(f"✅ Confirmado en bill_duplicated: {ticket_id}")

        # Actualizar export_status
        if status_path.exists():
            df_status = pd.read_excel(status_path)
            mask = df_status["ticketId"] == ticket_id

            if action == "reject":
                # Cambiar estado a aprobado (ya no es duplicado)
                df_status.loc[mask, "estado"] = "aprobado"
                df_status.loc[mask, "motivo"] = "Duplicado rechazado manualmente"
                df_status.loc[mask, "duplicadoDe"] = None
            else:
                # Confirmar duplicado
                df_status.loc[mask, "motivo"] = "Duplicado confirmado manualmente"

            df_status.to_excel(status_path, index=False)
            logger.info(f"✅ Actualizado export_status: {ticket_id}")

        return True

    except Exception as e:
        logger.error(f"❌ Error actualizando duplicado: {e}")
        return False


def update_local_ean_fix(
    date_str: str,
    original_index: int,
    corrected_ean: str
) -> bool:
    """
    Actualiza un EAN corregido en export_final

    Args:
        date_str: Fecha en formato YYYY-MM-DD
        original_index: Índice de la fila
        corrected_ean: EAN corregido

    Returns:
        True si se actualizó correctamente
    """
    try:
        folder_name = date_str.replace("-", "_")
        file_path = OUTPUT_DIR / folder_name / f"export_final_{folder_name}.xlsx"

        if not file_path.exists():
            return False

        df = pd.read_excel(file_path)
        mask = df["original_index"] == original_index

        if not mask.any():
            return False

        df.loc[mask, "input_ean"] = corrected_ean
        df.to_excel(file_path, index=False)
        logger.info(f"✅ EAN corregido: original_index={original_index}")
        return True

    except Exception as e:
        logger.error(f"❌ Error corrigiendo EAN: {e}")
        return False


def get_local_problematic_cases(date_str: str) -> Dict[str, List[Dict]]:
    """
    Extrae casos problemáticos de los datos locales

    Args:
        date_str: Fecha en formato YYYY-MM-DD

    Returns:
        Dict con listas de casos por categoría
    """
    problematic = {
        "no_match": [],
        "invalid_ean": [],
        "low_confidence": [],
        "duplicates": [],
    }

    data = load_local_data(date_str)

    # Procesar export_final para encontrar casos problemáticos
    df = data["export_final"]
    if not df.empty:
        # Sin match: donde matched == False o match_confidence es bajo
        if "matched" in df.columns:
            no_match_df = df[df["matched"] == False]
            for _, row in no_match_df.head(100).iterrows():  # Limitar a 100
                problematic["no_match"].append({
                    "original_index": int(row.get("original_index", 0)),
                    "ticket_id": row.get("ticketId", row.get("ticket_id", "N/A")),
                    "user_id": row.get("userId", "N/A"),
                    "product_name": row.get("input_name", row.get("name", "N/A")),
                    "ean": row.get("input_ean", row.get("ean", "N/A")),
                    "price": row.get("price", 0),
                    "date": date_str,
                })

        # Baja confianza: matched pero con confidence < 70
        if "match_confidence" in df.columns:
            low_conf_df = df[(df.get("matched", True) == True) & (df["match_confidence"] < 70)]
            for _, row in low_conf_df.head(50).iterrows():
                problematic["low_confidence"].append({
                    "original_index": int(row.get("original_index", 0)),
                    "ticket_id": row.get("ticketId", row.get("ticket_id", "N/A")),
                    "product_name": row.get("input_name", row.get("name", "N/A")),
                    "matched_product": row.get("matched_name", "N/A"),
                    "matched_id": row.get("product_id", "N/A"),
                    "confidence": row.get("match_confidence", 0),
                    "match_method": row.get("match_method", "unknown"),
                })

    # Procesar duplicados
    dup_df = data["bill_duplicated"]
    if not dup_df.empty:
        for _, row in dup_df.head(50).iterrows():
            problematic["duplicates"].append({
                "ticket_id": row.get("ticketId", row.get("ticket_id", "N/A")),
                "duplicate_of": row.get("duplicate_of", row.get("duplicado_de", "N/A")),
                "similarity_score": row.get("similarity_score", row.get("similaridad", 0)),
                "reason": row.get("reason", row.get("motivo", "Similar tickets")),
                "cuit": row.get("cuit", "N/A"),
                "total": row.get("total", 0),
            })

    return problematic


def get_local_batch_stats(date_str: str) -> Optional[Dict]:
    """
    Calcula estadísticas desde datos locales

    Args:
        date_str: Fecha en formato YYYY-MM-DD

    Returns:
        Dict con estadísticas o None
    """
    data = load_local_data(date_str)

    df_final = data["export_final"]
    df_status = data["export_status"]
    df_dup = data["bill_duplicated"]

    if df_final.empty and df_status.empty:
        return None

    # Calcular estadísticas
    total_items = len(df_final) if not df_final.empty else 0
    total_tickets = len(df_status) if not df_status.empty else 0

    matched = 0
    if not df_final.empty and "matched" in df_final.columns:
        matched = df_final["matched"].sum()

    return {
        "total_tickets": total_tickets,
        "unique_tickets": total_tickets - len(df_dup),
        "duplicates": len(df_dup),
        "eans_normalized": total_items,
        "products_matched": int(matched),
        "total_items": total_items,
    }


# =======================
# INICIALIZACIÓN
# =======================

# Inicializar modo en session_state
if "local_mode" not in st.session_state:
    # Por defecto, usar modo local si hay datos en output/
    st.session_state.local_mode = len(get_available_local_dates()) > 0

# Inicializar servicios en session_state (solo si no es modo local)
if "repo" not in st.session_state:
    st.session_state.repo = None
if "mod_repo" not in st.session_state:
    st.session_state.mod_repo = None
if "embedding_service" not in st.session_state:
    st.session_state.embedding_service = EmbeddingService()
if "matching_service" not in st.session_state:
    st.session_state.matching_service = ProductMatchingAdvancedService(
        st.session_state.embedding_service
    )
if "catalog_loaded" not in st.session_state:
    st.session_state.catalog_loaded = False


def init_remote_repos():
    """Inicializa repositorios remotos (DynamoDB) si no están inicializados"""
    if st.session_state.repo is None:
        st.session_state.repo = DynamoDBRepository()
    if st.session_state.mod_repo is None:
        st.session_state.mod_repo = ModerationDynamoDBRepository()


def load_catalog():
    """Pre-carga catálogo y modelo de embeddings"""
    if not st.session_state.catalog_loaded:
        with st.spinner("Cargando catálogo y modelo de embeddings..."):
            try:
                st.session_state.matching_service.preload_model()
                st.session_state.catalog_loaded = True
                st.success("✅ Catálogo y modelo cargados")
            except Exception as e:
                st.error(f"❌ Error cargando catálogo: {e}")


def get_problematic_tickets(date: str) -> Dict[str, List]:
    """
    Obtiene tickets con problemas de moderación

    Returns:
        Dict con listas de tickets problemáticos por categoría
    """
    # Usar modo local o remoto según configuración
    if st.session_state.local_mode:
        return get_local_problematic_cases(date)

    # Modo remoto (DynamoDB)
    try:
        init_remote_repos()
        return st.session_state.mod_repo.get_problematic_cases_by_date(date)
    except Exception as e:
        st.error(f"Error obteniendo casos problemáticos: {e}")
        return {
            "no_match": [],
            "invalid_ean": [],
            "low_confidence": [],
            "duplicates": [],
        }


def get_batch_stats(date: str) -> Optional[Dict]:
    """
    Obtiene estadísticas del batch para una fecha

    Returns:
        Dict con estadísticas o None
    """
    if st.session_state.local_mode:
        return get_local_batch_stats(date)

    # Modo remoto
    try:
        init_remote_repos()
        return st.session_state.mod_repo.get_batch_stats_by_date(date)
    except Exception as e:
        logger.error(f"Error obteniendo stats: {e}")
        return None


def _resolve_catalog_column(catalog_df: pd.DataFrame, possible_names: List[str]) -> Optional[str]:
    """Resuelve qué columna usar de una lista de posibles nombres."""
    for col in possible_names:
        if col in catalog_df.columns:
            return col
    return None


def search_in_catalog(query: str, top_k: int = 5) -> Optional[List[Dict]]:
    """Busca productos en el catálogo usando embeddings"""
    try:
        # Construir índice si no existe
        st.session_state.matching_service._build_faiss_index()

        if st.session_state.matching_service._catalog_df is None:
            return None

        # Cargar modelo
        st.session_state.matching_service._load_embedding_model()

        if st.session_state.matching_service._embedding_model is None:
            return None

        # Generar embedding
        import faiss
        query_embedding = st.session_state.matching_service._embedding_model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True
        ).astype('float32')

        # Búsqueda en FAISS
        distances, indices = st.session_state.matching_service._faiss_index.search(
            query_embedding,
            top_k
        )

        # Resolver columnas del catálogo dinámicamente
        catalog_df = st.session_state.matching_service._catalog_df
        name_col = _resolve_catalog_column(catalog_df, [
            "product_name", "productName", "Nombre", "nombre", "name", "description", "descripcion", "itemName", "title"
        ])
        brand_col = _resolve_catalog_column(catalog_df, [
            "brand", "marca", "Marca", "brand_name", "brandName"
        ])
        ean_col = _resolve_catalog_column(catalog_df, [
            "ean", "ean_normalized", "EAN", "barcode", "gtin", "codigo_barras"
        ])
        id_col = _resolve_catalog_column(catalog_df, [
            "product_id", "productId", "id", "ID", "codigo"
        ])

        # Obtener resultados
        results = []
        for i in range(len(indices[0])):
            idx = indices[0][i]
            score = distances[0][i]
            product = catalog_df.iloc[idx]

            results.append({
                'product_name': str(product[name_col]) if name_col else 'N/A',
                'brand': str(product[brand_col]) if brand_col else 'N/A',
                'ean': str(product[ean_col]) if ean_col else 'N/A',
                'product_id': str(product[id_col]) if id_col else 'N/A',
                'confidence': int(score * 100),
                'score': float(score)
            })

        return results

    except Exception as e:
        logger.error(f"Error en búsqueda: {e}")
        return None


# =======================
# SIDEBAR - Navegación
# =======================
st.sidebar.title("🔍 Moderación Deyappa")
st.sidebar.markdown("---")

# Toggle modo local/remoto
st.sidebar.subheader("📦 Fuente de Datos")
local_dates = get_available_local_dates()

st.session_state.local_mode = st.sidebar.toggle(
    "Modo Local (output/)",
    value=st.session_state.local_mode,
    help="Usa datos locales de output/ en vez de DynamoDB"
)

if st.session_state.local_mode:
    st.sidebar.success("📁 Leyendo de output/")
    if local_dates:
        st.sidebar.caption(f"Fechas disponibles: {len(local_dates)}")
    else:
        st.sidebar.warning("⚠️ No hay datos locales. Ejecuta el pipeline primero.")
else:
    st.sidebar.info("☁️ Leyendo de DynamoDB")

st.sidebar.markdown("---")

# Selector de fecha
if st.session_state.local_mode and local_dates:
    # En modo local, mostrar solo fechas disponibles
    selected_date_str = st.sidebar.selectbox(
        "Fecha a revisar",
        options=local_dates,
        index=0 if local_dates else None,
        help="Fechas con datos en output/"
    )
    date_str = selected_date_str if selected_date_str else datetime.now().strftime("%Y-%m-%d")
else:
    # En modo remoto, date picker normal
    selected_date = st.sidebar.date_input(
        "Fecha a revisar",
        value=datetime.now() - timedelta(days=1),
        max_value=datetime.now()
    )
    date_str = selected_date.strftime("%Y-%m-%d")

st.sidebar.markdown("---")

# Navegación
page = st.sidebar.radio(
    "Sección",
    [
        "📊 Dashboard",
        "❌ Sin Match",
        "🏷️ EANs Inválidos",
        "👥 Duplicados",
        "🔎 Búsqueda en Catálogo",
        "👤 Análisis Usuario",
        "🚨 Detección Fraude",
        "📋 Aprobar Batch"
    ]
)

st.sidebar.markdown("---")

# Info de configuración
with st.sidebar.expander("⚙️ Configuración"):
    st.text(f"Modo: {'Local' if st.session_state.local_mode else 'Remoto'}")
    st.text(f"Environment: {settings.environment}")
    st.text(f"Region: {settings.aws_region}")
    if st.session_state.local_mode:
        st.text(f"Output Dir: {OUTPUT_DIR}")
    else:
        st.text(f"Assets Bucket: {settings.s3_assets_bucket}")

# Pre-cargar catálogo
if st.sidebar.button("📥 Cargar Catálogo"):
    load_catalog()


# =======================
# PÁGINA: DASHBOARD
# =======================
if page == "📊 Dashboard":
    st.title(f"📊 Dashboard - {date_str}")

    st.markdown("""
    Vista general de los tickets procesados y casos pendientes de revisión manual.
    """)

    # Mostrar indicador de modo
    if st.session_state.local_mode:
        st.info(f"📁 **Modo Local** - Leyendo datos de `output/{date_str.replace('-', '_')}/`")
    else:
        st.info("☁️ **Modo Remoto** - Leyendo datos de DynamoDB")

    # Obtener estadísticas
    with st.spinner("Cargando estadísticas..."):
        batch_stats = get_batch_stats(date_str)
        problematic = get_problematic_tickets(date_str)

        if batch_stats:
            stats = {
                'total_tickets': batch_stats.get('total_tickets', 0),
                'unique_tickets': batch_stats.get('unique_tickets', 0),
                'duplicates': batch_stats.get('duplicates', 0),
                'eans_normalized': batch_stats.get('eans_normalized', 0),
                'products_matched': batch_stats.get('products_matched', 0),
                'no_match': len(problematic['no_match']),
                'invalid_ean': len(problematic['invalid_ean']),
                'low_confidence': len(problematic['low_confidence'])
            }
        else:
            st.warning(f"⚠️ No se encontraron estadísticas para {date_str}. Ejecuta primero: `python -m src.cli process-day --date {date_str}`")
            stats = {
                'total_tickets': 0,
                'unique_tickets': 0,
                'duplicates': 0,
                'eans_normalized': 0,
                'products_matched': 0,
                'no_match': 0,
                'invalid_ean': 0,
                'low_confidence': 0
            }

    # Métricas principales
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Total Tickets", stats['total_tickets'])
    with col2:
        st.metric("Tickets Únicos", stats['unique_tickets'])
    with col3:
        st.metric("Duplicados", stats['duplicates'])
    with col4:
        st.metric("Productos Matched", stats['products_matched'])

    st.markdown("---")

    # Casos pendientes
    st.subheader("⚠️ Casos Pendientes de Revisión")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric("Sin Match", stats['no_match'], delta_color="inverse")
    with col2:
        st.metric("EANs Inválidos", stats['invalid_ean'], delta_color="inverse")
    with col3:
        st.metric("Baja Confianza", stats['low_confidence'], delta_color="inverse")

    st.markdown("---")

    # Placeholder para gráficos
    st.info("📊 Gráficos y estadísticas detalladas se agregarán próximamente")


# =======================
# PÁGINA: SIN MATCH
# =======================
elif page == "❌ Sin Match":
    st.title(f"❌ Tickets sin Producto Matched - {date_str}")

    st.markdown("""
    Productos que no se pudieron matchear automáticamente.
    Busca manualmente en el catálogo y asigna el producto correcto.
    """)

    # Cargar tickets sin match
    with st.spinner("Cargando tickets sin match..."):
        problematic = get_problematic_tickets(date_str)
        tickets_no_match = problematic['no_match']

    if not tickets_no_match:
        st.success("✅ No hay tickets sin match para esta fecha")
    else:
        st.warning(f"⚠️ {len(tickets_no_match)} tickets sin match")

        # Mostrar cada ticket sin match
        for idx, ticket in enumerate(tickets_no_match):
            with st.expander(f"Ticket #{ticket.get('ticket_id', 'N/A')} - {ticket.get('product_name', 'N/A')}"):
                col1, col2 = st.columns([2, 1])

                with col1:
                    st.markdown("**Información del Producto:**")
                    st.text(f"Nombre: {ticket.get('product_name', 'N/A')}")
                    st.text(f"EAN: {ticket.get('ean', 'N/A')}")
                    st.text(f"Precio: ${ticket.get('price', 0):.2f}")

                with col2:
                    st.markdown("**Acción:**")
                    if st.button(f"🔍 Buscar en Catálogo", key=f"search_{idx}"):
                        st.session_state[f'search_query_{idx}'] = ticket.get('product_name', '')

                # Campo de búsqueda
                if f'search_query_{idx}' in st.session_state:
                    query = st.text_input(
                        "Buscar producto:",
                        value=st.session_state[f'search_query_{idx}'],
                        key=f"query_input_{idx}"
                    )

                    if st.button(f"Buscar", key=f"do_search_{idx}"):
                        results = search_in_catalog(query, top_k=5)

                        if results:
                            st.markdown("**Resultados:**")
                            for i, result in enumerate(results):
                                col_a, col_b, col_c = st.columns([3, 1, 1])
                                with col_a:
                                    st.text(f"{result['product_name']} - {result['brand']}")
                                    st.caption(f"EAN: {result['ean']} | Confianza: {result['confidence']}%")
                                with col_b:
                                    st.text(f"{result['confidence']}%")
                                with col_c:
                                    if st.button("✅ Asignar", key=f"assign_{idx}_{i}"):
                                        # Guardar asignación manual
                                        try:
                                            if st.session_state.local_mode:
                                                # Modo local: actualizar Excel
                                                success = update_local_product_match(
                                                    date_str=date_str,
                                                    original_index=ticket.get('original_index', 0),
                                                    product_data={
                                                        'product_id': result['product_id'],
                                                        'product_name': result['product_name'],
                                                        'brand': result['brand'],
                                                        'ean': result['ean'],
                                                        'confidence': result['confidence']
                                                    }
                                                )
                                                if success:
                                                    st.success("✅ Producto asignado correctamente en Excel")
                                                    st.rerun()
                                                else:
                                                    st.error("❌ Error al actualizar Excel")
                                            else:
                                                # Modo remoto: actualizar DynamoDB
                                                init_remote_repos()
                                                st.session_state.mod_repo.update_manual_correction(
                                                    ticket_id=ticket.get('ticket_id'),
                                                    moderator_id="streamlit_user",
                                                    correction_type="product_match",
                                                    correction_data={
                                                        'product_id': result['product_id'],
                                                        'product_name': result['product_name'],
                                                        'brand': result['brand'],
                                                        'ean': result['ean'],
                                                        'confidence': result['confidence'],
                                                        'method': 'manual_assignment'
                                                    }
                                                )
                                                st.success("✅ Producto asignado correctamente en DynamoDB")
                                                st.rerun()
                                        except Exception as e:
                                            st.error(f"❌ Error al asignar: {e}")
                        else:
                            st.warning("No se encontraron resultados")


# =======================
# PÁGINA: EANs INVÁLIDOS
# =======================
elif page == "🏷️ EANs Inválidos":
    st.title(f"🏷️ EANs Inválidos - {date_str}")

    st.markdown("""
    EANs que no pasaron la validación GS1 o no se pudieron normalizar.
    Corrige manualmente los EANs incorrectos.
    """)

    # Cargar EANs inválidos
    with st.spinner("Cargando EANs inválidos..."):
        problematic = get_problematic_tickets(date_str)
        invalid_eans = problematic['invalid_ean']

    if not invalid_eans:
        st.success("✅ No hay EANs inválidos para esta fecha")
    else:
        st.warning(f"⚠️ {len(invalid_eans)} EANs inválidos")

        # Tabla editable
        st.markdown("**Corregir EANs:**")

        for idx, ean_item in enumerate(invalid_eans):
            col1, col2, col3, col4 = st.columns([2, 2, 2, 1])

            with col1:
                st.text(f"Ticket: {ean_item.get('ticket_id', 'N/A')}")
            with col2:
                st.text(f"EAN Original: {ean_item.get('ean_original', 'N/A')}")
            with col3:
                corrected_ean = st.text_input(
                    "EAN Corregido:",
                    value="",
                    key=f"corrected_ean_{idx}"
                )
            with col4:
                if st.button("💾 Guardar", key=f"save_ean_{idx}"):
                    if corrected_ean:
                        # Guardar EAN corregido
                        try:
                            if st.session_state.local_mode:
                                # Modo local: actualizar Excel
                                success = update_local_ean_fix(
                                    date_str=date_str,
                                    original_index=ean_item.get('original_index', 0),
                                    corrected_ean=corrected_ean
                                )
                                if success:
                                    st.success("✅ EAN corregido guardado en Excel")
                                    st.rerun()
                                else:
                                    st.error("❌ Error al actualizar Excel")
                            else:
                                # Modo remoto: actualizar DynamoDB
                                init_remote_repos()
                                st.session_state.mod_repo.update_manual_correction(
                                    ticket_id=ean_item.get('ticket_id'),
                                    moderator_id="streamlit_user",
                                    correction_type="ean_fix",
                                    correction_data={
                                        'ean_original': ean_item.get('ean_original'),
                                        'ean_corrected': corrected_ean,
                                        'product_name': ean_item.get('product_name')
                                    }
                                )
                                st.success("✅ EAN corregido guardado en DynamoDB")
                                st.rerun()
                        except Exception as e:
                            st.error(f"❌ Error al guardar: {e}")
                    else:
                        st.warning("Ingresa un EAN válido")


# =======================
# PÁGINA: DUPLICADOS
# =======================
elif page == "👥 Duplicados":
    st.title(f"👥 Validación de Duplicados - {date_str}")

    st.markdown("""
    Tickets marcados como posibles duplicados.
    Valida si son duplicados reales o falsos positivos.
    """)

    # Cargar duplicados
    with st.spinner("Cargando duplicados..."):
        problematic = get_problematic_tickets(date_str)
        duplicates = problematic['duplicates']

    if not duplicates:
        st.success("✅ No hay duplicados para revisar")
    else:
        st.warning(f"⚠️ {len(duplicates)} duplicados para revisar")

        for idx, dup in enumerate(duplicates):
            with st.expander(f"Duplicado #{idx + 1} - Confianza: {dup.get('confidence', 0)}%"):
                col1, col2 = st.columns(2)

                with col1:
                    st.markdown("**Ticket Original:**")
                    st.text(f"ID: {dup.get('original_id', 'N/A')}")
                    st.text(f"CUIT: {dup.get('original_cuit', 'N/A')}")
                    st.text(f"Total: ${dup.get('original_total', 0):.2f}")

                with col2:
                    st.markdown("**Ticket Duplicado:**")
                    st.text(f"ID: {dup.get('duplicate_id', 'N/A')}")
                    st.text(f"CUIT: {dup.get('duplicate_cuit', 'N/A')}")
                    st.text(f"Total: ${dup.get('duplicate_total', 0):.2f}")

                st.markdown(f"**Razón:** {dup.get('reason', 'N/A')}")

                col_a, col_b, col_c = st.columns(3)

                with col_a:
                    if st.button("✅ Confirmar Duplicado", key=f"confirm_dup_{idx}"):
                        # Confirmar duplicado
                        try:
                            if st.session_state.local_mode:
                                # Modo local: actualizar Excel
                                success = update_local_duplicate_validation(
                                    date_str=date_str,
                                    ticket_id=dup.get('ticket_id'),
                                    action='confirm'
                                )
                                if success:
                                    st.success("✅ Duplicado confirmado en Excel")
                                    st.rerun()
                                else:
                                    st.error("❌ Error al actualizar Excel")
                            else:
                                # Modo remoto: actualizar DynamoDB
                                init_remote_repos()
                                st.session_state.mod_repo.update_manual_correction(
                                    ticket_id=dup.get('ticket_id'),
                                    moderator_id="streamlit_user",
                                    correction_type="duplicate_validation",
                                    correction_data={
                                        'action': 'confirm',
                                        'duplicate_of': dup.get('duplicate_of'),
                                        'reason': dup.get('reason'),
                                        'similarity_score': dup.get('similarity_score')
                                    }
                                )
                                st.success("✅ Duplicado confirmado en DynamoDB")
                                st.rerun()
                        except Exception as e:
                            st.error(f"❌ Error: {e}")

                with col_b:
                    if st.button("❌ No es Duplicado", key=f"reject_dup_{idx}"):
                        # Rechazar duplicado
                        try:
                            if st.session_state.local_mode:
                                # Modo local: actualizar Excel
                                success = update_local_duplicate_validation(
                                    date_str=date_str,
                                    ticket_id=dup.get('ticket_id'),
                                    action='reject'
                                )
                                if success:
                                    st.success("✅ Duplicado rechazado (falso positivo) en Excel")
                                    st.rerun()
                                else:
                                    st.error("❌ Error al actualizar Excel")
                            else:
                                # Modo remoto: actualizar DynamoDB
                                init_remote_repos()
                                st.session_state.mod_repo.update_manual_correction(
                                    ticket_id=dup.get('ticket_id'),
                                    moderator_id="streamlit_user",
                                    correction_type="duplicate_validation",
                                    correction_data={
                                        'action': 'reject',
                                        'duplicate_of': dup.get('duplicate_of'),
                                        'reason': 'False positive - not a duplicate'
                                    }
                                )
                                st.success("✅ Duplicado rechazado (falso positivo) en DynamoDB")
                                st.rerun()
                        except Exception as e:
                            st.error(f"❌ Error: {e}")

                with col_c:
                    if st.button("⏭️ Omitir", key=f"skip_dup_{idx}"):
                        st.info("Omitido")


# =======================
# PÁGINA: BÚSQUEDA
# =======================
elif page == "🔎 Búsqueda en Catálogo":
    st.title("🔎 Búsqueda en Catálogo")

    st.markdown("""
    Busca productos en el catálogo usando matching semántico con embeddings.
    Útil para encontrar productos manualmente.
    """)

    # Pre-cargar catálogo si no está cargado
    if not st.session_state.catalog_loaded:
        st.warning("⚠️ El catálogo no está cargado. Haz clic en 'Cargar Catálogo' en el sidebar.")
    else:
        # Campo de búsqueda
        query = st.text_input(
            "Buscar producto:",
            placeholder="Ej: leche entera la serenisima",
            help="Ingresa el nombre del producto a buscar"
        )

        col1, col2 = st.columns([1, 4])
        with col1:
            top_k = st.number_input("Resultados:", min_value=1, max_value=20, value=5)

        if st.button("🔍 Buscar", type="primary"):
            if query:
                with st.spinner("Buscando..."):
                    results = search_in_catalog(query, top_k=top_k)

                if results:
                    st.success(f"✅ Encontrados {len(results)} resultados")

                    # Mostrar resultados en tabla
                    df_results = pd.DataFrame(results)
                    df_results = df_results[[
                        'product_name', 'brand', 'ean', 'product_id', 'confidence', 'score'
                    ]]
                    df_results.columns = [
                        'Producto', 'Marca', 'EAN', 'Product ID', 'Confianza (%)', 'Score'
                    ]

                    st.dataframe(df_results, use_container_width=True)

                    # Detalles expandibles
                    st.markdown("---")
                    st.markdown("**Detalles de Resultados:**")

                    for i, result in enumerate(results):
                        with st.expander(f"#{i+1} - {result['product_name']} ({result['confidence']}%)"):
                            col1, col2 = st.columns(2)
                            with col1:
                                st.markdown(f"**Producto:** {result['product_name']}")
                                st.markdown(f"**Marca:** {result['brand']}")
                            with col2:
                                st.markdown(f"**EAN:** {result['ean']}")
                                st.markdown(f"**Product ID:** {result['product_id']}")

                            st.markdown(f"**Confianza:** {result['confidence']}%")
                            st.markdown(f"**Score:** {result['score']:.4f}")
                else:
                    st.warning("⚠️ No se encontraron resultados")
            else:
                st.warning("⚠️ Ingresa un término de búsqueda")


# =======================
# PÁGINA: ANÁLISIS USUARIO
# =======================
elif page == "👤 Análisis Usuario":
    st.title("👤 Análisis por Usuario")

    st.markdown("""
    Analiza el historial completo de un usuario: tickets procesados, estadísticas,
    patrones de comportamiento y posibles anomalías.
    """)

    if st.session_state.local_mode:
        st.warning("⚠️ Esta funcionalidad solo está disponible en modo remoto (DynamoDB)")
        st.info("Desactiva el 'Modo Local' en el sidebar para usar esta función.")
    else:
        # Input de usuario
        user_id = st.text_input(
            "ID de Usuario:",
            placeholder="Ej: user_abc123",
            help="Ingresa el ID del usuario a analizar"
        )

        if st.button("🔍 Analizar Usuario", type="primary"):
            if user_id:
                with st.spinner("Obteniendo datos del usuario..."):
                    try:
                        init_remote_repos()

                        # Obtener estadísticas
                        stats = st.session_state.mod_repo.get_user_stats(user_id)

                        if stats:
                            # Métricas principales
                            st.subheader("📊 Estadísticas del Usuario")

                            col1, col2, col3, col4 = st.columns(4)
                            with col1:
                                st.metric("Total Tickets", stats['total_tickets'])
                            with col2:
                                st.metric("Aprobados", stats['approved'])
                            with col3:
                                st.metric("Duplicados", stats['duplicated'])
                            with col4:
                                st.metric("Sin Match", stats['no_match'])

                            st.markdown("---")

                            col1, col2, col3 = st.columns(3)
                            with col1:
                                # Color según tasa de duplicados
                                dup_rate = stats['duplicate_rate']
                                delta_color = "inverse" if dup_rate > 30 else "normal"
                                st.metric(
                                    "Tasa de Duplicados",
                                    f"{dup_rate}%",
                                    delta=f"{'🚨 Alta' if dup_rate > 30 else '✅ Normal'}",
                                    delta_color=delta_color
                                )
                            with col2:
                                st.metric("Tasa de Match", f"{stats['match_rate']}%")
                            with col3:
                                st.metric("Confianza Promedio", f"{stats['avg_confidence']}%")

                            st.markdown("---")

                            # Alertas de comportamiento
                            st.subheader("🚨 Alertas de Comportamiento")

                            alerts = []
                            if stats['duplicate_rate'] > 50:
                                alerts.append(("🔴", "CRÍTICO", f"Tasa de duplicados muy alta: {stats['duplicate_rate']}%"))
                            elif stats['duplicate_rate'] > 30:
                                alerts.append(("🟡", "ADVERTENCIA", f"Tasa de duplicados elevada: {stats['duplicate_rate']}%"))

                            if stats['match_rate'] < 50:
                                alerts.append(("🟡", "ADVERTENCIA", f"Tasa de match muy baja: {stats['match_rate']}%"))

                            if stats['avg_confidence'] < 60:
                                alerts.append(("🟡", "ADVERTENCIA", f"Confianza promedio baja: {stats['avg_confidence']}%"))

                            if stats['total_tickets'] > 100:
                                alerts.append(("🔵", "INFO", f"Usuario muy activo: {stats['total_tickets']} tickets"))

                            if not alerts:
                                st.success("✅ No se detectaron anomalías en el comportamiento del usuario")
                            else:
                                for emoji, level, message in alerts:
                                    if level == "CRÍTICO":
                                        st.error(f"{emoji} **{level}**: {message}")
                                    elif level == "ADVERTENCIA":
                                        st.warning(f"{emoji} **{level}**: {message}")
                                    else:
                                        st.info(f"{emoji} **{level}**: {message}")

                            st.markdown("---")

                            # Historial de tickets
                            st.subheader("📜 Últimos Tickets")

                            tickets_result = st.session_state.mod_repo.get_user_tickets(user_id, limit=20)
                            tickets = tickets_result.get('items', [])

                            if tickets:
                                # Crear DataFrame para mostrar
                                df_tickets = pd.DataFrame([
                                    {
                                        'Ticket ID': t.get('ticketId', 'N/A'),
                                        'Fecha': t.get('date', 'N/A'),
                                        'Estado': t.get('status', 'N/A'),
                                        'Duplicado De': t.get('duplicate_of', '-'),
                                        'Confianza': t.get('match_confidence', '-'),
                                    }
                                    for t in tickets
                                ])

                                st.dataframe(df_tickets, use_container_width=True)
                            else:
                                st.info("No se encontraron tickets para este usuario")
                        else:
                            st.warning(f"⚠️ No se encontraron datos para el usuario: {user_id}")

                    except Exception as e:
                        st.error(f"❌ Error al analizar usuario: {e}")
            else:
                st.warning("⚠️ Ingresa un ID de usuario")


# =======================
# PÁGINA: DETECCIÓN FRAUDE
# =======================
elif page == "🚨 Detección Fraude":
    st.title("🚨 Detección de Fraude")

    st.markdown("""
    Identifica usuarios con comportamiento sospechoso basándose en patrones de:
    - Alta tasa de tickets duplicados
    - Baja tasa de productos matched
    - Actividad inusual
    """)

    if st.session_state.local_mode:
        st.warning("⚠️ Esta funcionalidad solo está disponible en modo remoto (DynamoDB)")
        st.info("Desactiva el 'Modo Local' en el sidebar para usar esta función.")
    else:
        st.subheader("⚙️ Configuración de Detección")

        col1, col2, col3 = st.columns(3)
        with col1:
            threshold_duplicates = st.slider(
                "Umbral duplicados (%)",
                min_value=10,
                max_value=80,
                value=40,
                help="Usuarios con tasa de duplicados mayor a este valor serán marcados"
            )
        with col2:
            threshold_match = st.slider(
                "Umbral match mínimo (%)",
                min_value=20,
                max_value=80,
                value=50,
                help="Usuarios con tasa de match menor a este valor serán marcados"
            )
        with col3:
            min_tickets = st.number_input(
                "Mínimo tickets",
                min_value=5,
                max_value=50,
                value=10,
                help="Solo analizar usuarios con al menos este número de tickets"
            )

        st.markdown("---")

        if st.button("🔍 Ejecutar Análisis de Fraude", type="primary"):
            with st.spinner("Analizando usuarios... Esto puede tardar unos minutos."):
                try:
                    init_remote_repos()

                    # Obtener usuarios únicos de las últimas fechas
                    st.info("📊 Obteniendo usuarios de los últimos días...")

                    # Obtener datos de los últimos 7 días
                    suspicious_users = []
                    analyzed_users = set()

                    for i in range(7):
                        check_date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")

                        try:
                            problematic = st.session_state.mod_repo.get_problematic_cases_by_date(check_date)

                            # Extraer user_ids únicos
                            for category in problematic.values():
                                for case in category:
                                    user_id = case.get('user_id')
                                    if user_id and user_id != 'N/A' and user_id not in analyzed_users:
                                        analyzed_users.add(user_id)
                        except Exception:
                            continue

                    st.info(f"📊 Analizando {len(analyzed_users)} usuarios encontrados...")

                    progress_bar = st.progress(0)

                    for idx, user_id in enumerate(analyzed_users):
                        try:
                            stats = st.session_state.mod_repo.get_user_stats(user_id)

                            if stats and stats['total_tickets'] >= min_tickets:
                                # Evaluar si es sospechoso
                                is_suspicious = False
                                reasons = []
                                fraud_score = 0

                                if stats['duplicate_rate'] > threshold_duplicates:
                                    is_suspicious = True
                                    reasons.append(f"Duplicados: {stats['duplicate_rate']}%")
                                    fraud_score += stats['duplicate_rate']

                                if stats['match_rate'] < threshold_match:
                                    is_suspicious = True
                                    reasons.append(f"Match: {stats['match_rate']}%")
                                    fraud_score += (100 - stats['match_rate'])

                                if is_suspicious:
                                    suspicious_users.append({
                                        'user_id': user_id,
                                        'total_tickets': stats['total_tickets'],
                                        'duplicate_rate': stats['duplicate_rate'],
                                        'match_rate': stats['match_rate'],
                                        'avg_confidence': stats['avg_confidence'],
                                        'fraud_score': round(fraud_score / 2, 1),
                                        'reasons': ', '.join(reasons)
                                    })
                        except Exception:
                            continue

                        progress_bar.progress((idx + 1) / len(analyzed_users))

                    progress_bar.empty()

                    # Mostrar resultados
                    st.markdown("---")
                    st.subheader("📋 Resultados del Análisis")

                    if suspicious_users:
                        # Ordenar por fraud_score
                        suspicious_users.sort(key=lambda x: x['fraud_score'], reverse=True)

                        st.error(f"🚨 **Se encontraron {len(suspicious_users)} usuarios sospechosos**")

                        # Crear DataFrame
                        df_suspicious = pd.DataFrame(suspicious_users)
                        df_suspicious.columns = [
                            'User ID', 'Total Tickets', 'Duplicados (%)',
                            'Match (%)', 'Confianza (%)', 'Fraud Score', 'Razones'
                        ]

                        # Colorear por fraud score
                        def highlight_fraud(row):
                            score = row['Fraud Score']
                            if score >= 60:
                                return ['background-color: rgba(220, 53, 69, 0.3)'] * len(row)
                            elif score >= 40:
                                return ['background-color: rgba(255, 193, 7, 0.3)'] * len(row)
                            else:
                                return [''] * len(row)

                        st.dataframe(
                            df_suspicious.style.apply(highlight_fraud, axis=1),
                            use_container_width=True
                        )

                        # Detalle expandible
                        st.markdown("---")
                        st.markdown("**Detalle de Usuarios Sospechosos:**")

                        for user in suspicious_users[:10]:  # Top 10
                            with st.expander(f"🚨 {user['user_id']} (Score: {user['fraud_score']})"):
                                col1, col2, col3 = st.columns(3)
                                with col1:
                                    st.metric("Total Tickets", user['total_tickets'])
                                with col2:
                                    st.metric("Duplicados", f"{user['duplicate_rate']}%")
                                with col3:
                                    st.metric("Match", f"{user['match_rate']}%")

                                st.markdown(f"**Razones:** {user['reasons']}")

                                if st.button(f"📊 Ver detalles completos", key=f"detail_{user['user_id']}"):
                                    st.session_state['analyze_user'] = user['user_id']
                                    st.info("Usa la página 'Análisis Usuario' para ver el historial completo")

                        # Exportar
                        st.markdown("---")
                        csv = df_suspicious.to_csv(index=False)
                        st.download_button(
                            label="📥 Descargar Reporte CSV",
                            data=csv,
                            file_name=f"usuarios_sospechosos_{datetime.now().strftime('%Y%m%d')}.csv",
                            mime="text/csv"
                        )
                    else:
                        st.success("✅ No se encontraron usuarios sospechosos con los umbrales configurados")
                        st.info(f"Se analizaron {len(analyzed_users)} usuarios")

                except Exception as e:
                    st.error(f"❌ Error durante el análisis: {e}")
                    logger.error(f"Error en detección de fraude: {e}")


# =======================
# PÁGINA: APROBAR BATCH
# =======================
elif page == "📋 Aprobar Batch":
    st.title(f"📋 Aprobar Batch - {date_str}")

    st.markdown("""
    **Paso final del flujo de moderación**: Aprobar los tickets revisados para que los usuarios reciban cashback.

    Esta acción actualiza la tabla `bills-table` en DynamoDB.
    """)

    # Verificar modo
    if st.session_state.local_mode:
        st.warning("⚠️ **Modo Local**: Los datos se leerán del Excel pero la aprobación se hará en DynamoDB real.")
        st.info("💡 Asegúrate de que las correcciones manuales estén guardadas en el Excel antes de aprobar.")
    else:
        st.info("☁️ **Modo Remoto**: Los datos se leerán de DynamoDB moderation-results.")

    st.markdown("---")

    # Cargar datos para preview
    if st.session_state.local_mode:
        # Modo local: leer del Excel
        data = load_local_data(date_str)

        if data["export_final"].empty:
            st.warning(f"⚠️ No se encontraron datos en output/{date_str.replace('-', '_')}/")
            st.info("Ejecuta primero `python -m src.cli process-day --dryrun` para generar los datos.")
        else:
            df = data["export_final"]

            # Mostrar resumen
            st.subheader("📊 Resumen de Tickets")

            col1, col2, col3, col4 = st.columns(4)

            # Contar estados
            total = len(df)
            status_col = "export_final" if "export_final" in df.columns else "estado"
            if status_col in df.columns:
                approved = len(df[df[status_col].isin(["aprobado", "approved", "APROBADO"])])
                duplicated = len(df[df[status_col].isin(["duplicado", "duplicated", "DUPLICADO"])])
            else:
                approved = total
                duplicated = 0

            with col1:
                st.metric("Total Tickets", total)
            with col2:
                st.metric("Aprobados", approved, delta=None)
            with col3:
                st.metric("Duplicados", duplicated, delta=None)
            with col4:
                st.metric("Otros", total - approved - duplicated)

            st.markdown("---")

            # Preview de los tickets
            st.subheader("👁️ Preview de Tickets a Aprobar")

            # Preparar datos para mostrar
            preview_cols = ["ticketId", "userId", "estado", "duplicadoDe", "similitud"]
            available_cols = [c for c in preview_cols if c in df.columns]

            if "id" in df.columns and "ticketId" not in df.columns:
                df = df.rename(columns={"id": "ticketId"})
                available_cols = ["ticketId"] + [c for c in preview_cols[1:] if c in df.columns]

            if available_cols:
                st.dataframe(
                    df[available_cols].head(100),
                    use_container_width=True,
                    height=400
                )

                if len(df) > 100:
                    st.caption(f"Mostrando 100 de {len(df)} tickets")

            st.markdown("---")

            # Botón de aprobación
            st.subheader("✅ Confirmar Aprobación")

            st.warning("""
            ⚠️ **ATENCIÓN**: Esta acción es irreversible y actualizará la tabla `bills-table` en DynamoDB.
            Los usuarios recibirán cashback por los tickets aprobados.
            """)

            moderator_id = st.text_input("ID del Moderador", value="moderator", key="batch_moderator_id")

            col1, col2 = st.columns(2)

            with col1:
                confirm_checkbox = st.checkbox("Confirmo que he revisado los tickets y quiero aprobar este batch")

            with col2:
                if st.button("🚀 Aprobar Batch", disabled=not confirm_checkbox, type="primary"):
                    try:
                        with st.spinner("Aprobando tickets en DynamoDB..."):
                            # Preparar lista de tickets
                            tickets_to_approve = []

                            for _, row in df.iterrows():
                                ticket_id = row.get("ticketId", row.get("id"))
                                status = row.get("estado", "aprobado")

                                # Mapear estado
                                if status in ["duplicado", "DUPLICADO", "duplicated"]:
                                    final_status = "duplicated"
                                    duplicate_of = row.get("duplicadoDe")
                                else:
                                    final_status = "approved"
                                    duplicate_of = None

                                tickets_to_approve.append({
                                    "ticket_id": str(ticket_id),
                                    "status": final_status,
                                    "duplicate_of": str(duplicate_of) if duplicate_of and duplicate_of != "-" else None
                                })

                            # Ejecutar aprobación
                            if st.session_state.mod_repo is None:
                                # Crear conexión a DynamoDB
                                mod_repo = ModerationDynamoDBRepository()
                            else:
                                mod_repo = st.session_state.mod_repo

                            results = mod_repo.approve_tickets_batch(
                                tickets=tickets_to_approve,
                                moderator_id=moderator_id
                            )

                            # Mostrar resultados
                            st.success(f"""
                            ✅ **Batch aprobado exitosamente**

                            - Tickets aprobados: {results['approved']}
                            - Tickets duplicados: {results['duplicated']}
                            - Errores: {results['errors']}
                            """)

                            if results['errors'] > 0:
                                st.warning(f"⚠️ Hubo {results['errors']} errores. Revisa los logs para más detalles.")

                    except Exception as e:
                        st.error(f"❌ Error al aprobar batch: {e}")
                        logger.error(f"Error en approve batch: {e}")

    else:
        # Modo remoto: leer de DynamoDB moderation-results
        if st.session_state.mod_repo:
            try:
                tickets = st.session_state.mod_repo.get_tickets_pending_approval(date_str)

                if not tickets:
                    st.warning(f"⚠️ No se encontraron tickets para aprobar en {date_str}")
                    st.info("Ejecuta primero `python -m src.cli process-day` para procesar los tickets.")
                else:
                    # Mostrar resumen
                    st.subheader("📊 Resumen de Tickets")

                    col1, col2, col3 = st.columns(3)

                    total = len(tickets)
                    approved = sum(1 for t in tickets if t['final_status'] == 'approved')
                    duplicated = sum(1 for t in tickets if t['final_status'] == 'duplicated')

                    with col1:
                        st.metric("Total Tickets", total)
                    with col2:
                        st.metric("A Aprobar", approved)
                    with col3:
                        st.metric("Duplicados", duplicated)

                    st.markdown("---")

                    # Preview
                    st.subheader("👁️ Preview de Tickets")

                    df_preview = pd.DataFrame(tickets)
                    st.dataframe(
                        df_preview[["ticket_id", "user_id", "moderation_status", "final_status", "duplicate_of"]].head(100),
                        use_container_width=True,
                        height=400
                    )

                    if len(tickets) > 100:
                        st.caption(f"Mostrando 100 de {len(tickets)} tickets")

                    st.markdown("---")

                    # Botón de aprobación
                    st.subheader("✅ Confirmar Aprobación")

                    st.warning("""
                    ⚠️ **ATENCIÓN**: Esta acción es irreversible y actualizará la tabla `bills-table` en DynamoDB.
                    """)

                    moderator_id = st.text_input("ID del Moderador", value="moderator", key="batch_mod_remote")

                    col1, col2 = st.columns(2)

                    with col1:
                        confirm_checkbox = st.checkbox("Confirmo que he revisado los tickets", key="confirm_remote")

                    with col2:
                        if st.button("🚀 Aprobar Batch", disabled=not confirm_checkbox, type="primary", key="btn_approve_remote"):
                            try:
                                with st.spinner("Aprobando tickets..."):
                                    # Preparar lista
                                    tickets_to_approve = [
                                        {
                                            "ticket_id": t["ticket_id"],
                                            "status": t["final_status"],
                                            "duplicate_of": t.get("duplicate_of")
                                        }
                                        for t in tickets
                                    ]

                                    results = st.session_state.mod_repo.approve_tickets_batch(
                                        tickets=tickets_to_approve,
                                        moderator_id=moderator_id
                                    )

                                    st.success(f"""
                                    ✅ **Batch aprobado exitosamente**

                                    - Aprobados: {results['approved']}
                                    - Duplicados: {results['duplicated']}
                                    - Errores: {results['errors']}
                                    """)

                            except Exception as e:
                                st.error(f"❌ Error: {e}")

            except Exception as e:
                st.error(f"❌ Error obteniendo tickets: {e}")
        else:
            st.error("❌ No hay conexión a DynamoDB. Verifica tu configuración.")


# =======================
# FOOTER
# =======================
st.markdown("---")
mode_indicator = "📁 Local" if st.session_state.local_mode else "☁️ DynamoDB"
st.caption(f"Deyappa Moderation Dashboard v0.8.0 | {mode_indicator} | Environment: {settings.environment}")
