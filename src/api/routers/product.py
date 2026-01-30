"""Router para matching de productos."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.dependencies import get_product_matching_service, get_brands_catalog
from src.api.schemas.product import (
    MatchedProduct,
    ProductMatchBatchRequest,
    ProductMatchBatchResponse,
    ProductMatchRequest,
    ProductMatchResponse,
)
from src.services.product_matching import ProductMatchingService

router = APIRouter(prefix="/product", tags=["Product Matching"])


def _match_single_product(
    request: ProductMatchRequest,
    matching_service: ProductMatchingService,
    brands_catalog: list[dict],
) -> ProductMatchResponse:
    """
    Realiza matching de un producto contra el catálogo.

    Estrategia de matching (en orden):
    1. Si tiene EAN → buscar por EAN exacto
    2. Fuzzy matching por nombre + marca
    """
    matches: list[MatchedProduct] = []

    # Preparar nombre para búsqueda
    search_name = request.product_name.lower()
    if request.brand:
        search_name_with_brand = f"{request.brand.lower()} {search_name}"
    else:
        search_name_with_brand = search_name

    # Buscar en el catálogo usando fuzzy matching
    from rapidfuzz import fuzz

    scored_products: list[tuple[dict, float, str]] = []

    for product in brands_catalog:
        catalog_name = product.get("Nombre", product.get("name", "")).lower()
        catalog_brand = product.get("Marca", product.get("brand", "")).lower()
        catalog_ean = product.get("EAN", product.get("ean", ""))

        # 1. Match exacto por EAN (prioridad máxima)
        if request.ean and catalog_ean and str(request.ean) == str(catalog_ean):
            scored_products.append((product, 100.0, "exact_ean"))
            continue

        # 2. Fuzzy matching por nombre
        # Calcular score combinando partial_ratio y token_sort_ratio
        name_score = fuzz.partial_ratio(search_name, catalog_name)
        token_score = fuzz.token_sort_ratio(search_name, catalog_name)

        # Si se proporciona marca, incluirla en el score
        if request.brand and catalog_brand:
            brand_score = fuzz.partial_ratio(request.brand.lower(), catalog_brand)
            # Ponderar: 60% nombre, 40% marca
            combined_score = (max(name_score, token_score) * 0.6) + (brand_score * 0.4)
        else:
            combined_score = max(name_score, token_score)

        if combined_score >= 40:  # Umbral mínimo para considerar
            scored_products.append((product, combined_score, "fuzzy"))

    # Ordenar por score descendente y tomar top_k
    scored_products.sort(key=lambda x: x[1], reverse=True)
    top_matches = scored_products[: request.top_k]

    # Convertir a MatchedProduct
    for product, score, match_type in top_matches:
        matches.append(
            MatchedProduct(
                product_id=product.get("id", product.get("brandId")),
                product_name=product.get("Nombre", product.get("name", "")),
                brand=product.get("Marca", product.get("brand")),
                ean=product.get("EAN", product.get("ean")),
                confidence=round(score, 2),
                match_type=match_type,
            )
        )

    # Determinar mejor match (confidence >= 50)
    best_match = matches[0] if matches and matches[0].confidence >= 50 else None

    return ProductMatchResponse(
        query=request.product_name,
        matches=matches,
        best_match=best_match,
        has_match=best_match is not None,
    )


@router.post(
    "/match",
    response_model=ProductMatchResponse,
    summary="Match de un producto",
    description="Busca un producto en el catálogo usando fuzzy matching.",
    responses={
        200: {"description": "Resultados de matching"},
        422: {"description": "Error de validación en el request"},
        503: {"description": "Catálogo no disponible"},
    },
)
async def match_product(
    request: ProductMatchRequest,
    matching_service: ProductMatchingService = Depends(get_product_matching_service),
    brands_catalog: list[dict] = Depends(get_brands_catalog),
) -> ProductMatchResponse:
    """
    Busca un producto en el catálogo de marcas.

    **Algoritmo de matching:**
    1. Si se proporciona EAN → match exacto (100% confianza)
    2. Fuzzy matching usando rapidfuzz:
       - partial_ratio: detecta substrings
       - token_sort_ratio: insensible al orden de palabras
    3. Si se proporciona marca → pondera 60% nombre + 40% marca

    **Casos de uso:**
    - Complementar Vertex AI cuando falla
    - Validación rápida de productos
    - Búsqueda en catálogo sin embeddings (más rápido)

    **Nota:** Este endpoint usa matching básico (fuzzy).
    Para matching avanzado con embeddings, use el pipeline batch.
    """
    if not brands_catalog:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Catálogo de productos no disponible",
        )

    return _match_single_product(request, matching_service, brands_catalog)


@router.post(
    "/match/batch",
    response_model=ProductMatchBatchResponse,
    summary="Match de múltiples productos",
    description="Busca múltiples productos en el catálogo (máximo 50).",
    responses={
        200: {"description": "Resultados de matching"},
        422: {"description": "Error de validación en el request"},
        503: {"description": "Catálogo no disponible"},
    },
)
async def match_products_batch(
    request: ProductMatchBatchRequest,
    matching_service: ProductMatchingService = Depends(get_product_matching_service),
    brands_catalog: list[dict] = Depends(get_brands_catalog),
) -> ProductMatchBatchResponse:
    """
    Busca múltiples productos en el catálogo.

    **Límite:** Máximo 50 productos por request.

    Útil para:
    - Validar todos los productos de un ticket
    - Importación masiva
    - Pre-procesamiento antes del pipeline batch
    """
    if not brands_catalog:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Catálogo de productos no disponible",
        )

    results: list[ProductMatchResponse] = []

    for product_request in request.products:
        result = _match_single_product(product_request, matching_service, brands_catalog)
        results.append(result)

    matched_count = sum(1 for r in results if r.has_match)

    return ProductMatchBatchResponse(
        results=results,
        total=len(results),
        matched_count=matched_count,
        unmatched_count=len(results) - matched_count,
    )
