from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException

from app.api.v1.dependencies import (
    get_product_catalog_materializer,
    get_product_catalog_repository,
)
from app.modules.bronze.application.datasets import ArtifactUnavailable
from app.modules.silver.products.application.materializer import (
    ProductCatalogMaterializationError,
    ProductCatalogSilverMaterializer,
)
from app.modules.silver.products.infrastructure.persistence.repository import (
    SqlAlchemyProductCatalogRepository,
)

router = APIRouter(prefix="/api/v1/products", tags=["products"])


@router.get("/catalog/status")
def get_product_catalog_status(
    repository: SqlAlchemyProductCatalogRepository = Depends(
        get_product_catalog_repository
    ),
):
    return asdict(repository.get_status())


@router.post("/catalog/materialize")
def materialize_product_catalog(
    materializer: ProductCatalogSilverMaterializer = Depends(
        get_product_catalog_materializer
    ),
):
    try:
        result = materializer.materialize()
    except ProductCatalogMaterializationError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ArtifactUnavailable as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
    return asdict(result)
