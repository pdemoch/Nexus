from fastapi import APIRouter

from app.api.v1.routes import bronze_imports, datasets, planning, products, runs, system

router = APIRouter()
router.include_router(bronze_imports.router)
router.include_router(datasets.router)
router.include_router(planning.router)
router.include_router(products.router)
router.include_router(runs.router)
router.include_router(system.router)
