"""
Streamlit Dashboard para Revisión de Moderación

Interfaz web para que moderadores revisen y corrijan:
- Tickets sin productos matched
- EANs inválidos o sin match
- Duplicados marcados incorrectamente
"""
import streamlit as st
from datetime import datetime, timedelta
from typing import Optional, List, Dict
import pandas as pd

from src.config.logger import logger
from src.config.settings import settings
from src.repositories.dynamodb_repository import DynamoDBRepository
from src.repositories.moderation_dynamodb_repository import ModerationDynamoDBRepository
from src.services.embedding_service import EmbeddingService
from src.services.product_matching_advanced import ProductMatchingAdvancedService


# Configuración de la página
st.set_page_config(
    page_title="Moderación Deyappa",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Inicializar servicios en session_state
if 'repo' not in st.session_state:
    st.session_state.repo = DynamoDBRepository()
if 'mod_repo' not in st.session_state:
    st.session_state.mod_repo = ModerationDynamoDBRepository()
if 'embedding_service' not in st.session_state:
    st.session_state.embedding_service = EmbeddingService()
if 'matching_service' not in st.session_state:
    st.session_state.matching_service = ProductMatchingAdvancedService(
        st.session_state.embedding_service
    )
if 'catalog_loaded' not in st.session_state:
    st.session_state.catalog_loaded = False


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
    try:
        return st.session_state.mod_repo.get_problematic_cases_by_date(date)
    except Exception as e:
        st.error(f"Error obteniendo casos problemáticos: {e}")
        return {
            'no_match': [],
            'invalid_ean': [],
            'low_confidence': [],
            'duplicates': []
        }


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

        # Obtener resultados
        results = []
        for i in range(len(indices[0])):
            idx = indices[0][i]
            score = distances[0][i]
            product = st.session_state.matching_service._catalog_df.iloc[idx]

            results.append({
                'product_id': product.get('product_id', product.get('productId', 'N/A')),
                'product_name': product.get('product_name', product.get('nombre', 'N/A')),
                'brand': product.get('brand', product.get('marca', 'N/A')),
                'ean': product.get('ean', 'N/A'),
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

# Selector de fecha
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
        "🔎 Búsqueda en Catálogo"
    ]
)

st.sidebar.markdown("---")

# Info de configuración
with st.sidebar.expander("⚙️ Configuración"):
    st.text(f"Environment: {settings.environment}")
    st.text(f"Region: {settings.aws_region}")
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

    # Obtener estadísticas
    with st.spinner("Cargando estadísticas..."):
        batch_stats = st.session_state.mod_repo.get_batch_stats_by_date(date_str)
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
                                            st.success("✅ Producto asignado correctamente")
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
                            st.success("✅ EAN corregido guardado")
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
                            st.success("✅ Duplicado confirmado")
                        except Exception as e:
                            st.error(f"❌ Error: {e}")

                with col_b:
                    if st.button("❌ No es Duplicado", key=f"reject_dup_{idx}"):
                        # Rechazar duplicado
                        try:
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
                            st.success("✅ Duplicado rechazado (falso positivo)")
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

                    # Colorear por confianza
                    def highlight_confidence(row):
                        if row['Confianza (%)'] >= 80:
                            return ['background-color: #d4edda'] * len(row)
                        elif row['Confianza (%)'] >= 60:
                            return ['background-color: #fff3cd'] * len(row)
                        else:
                            return ['background-color: #f8d7da'] * len(row)

                    st.dataframe(
                        df_results.style.apply(highlight_confidence, axis=1),
                        use_container_width=True
                    )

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
# FOOTER
# =======================
st.markdown("---")
st.caption(f"Deyappa Moderation Dashboard v0.5.0 | Environment: {settings.environment}")
