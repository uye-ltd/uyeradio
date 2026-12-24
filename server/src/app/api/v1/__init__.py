from fastapi import APIRouter

from app.api.errors import PROBLEM_RESPONSES
from app.api.v1.private import router as private_router
from app.api.v1.public import router as public_router

router = APIRouter(prefix="/api/v1", responses=PROBLEM_RESPONSES)
router.include_router(public_router)
router.include_router(private_router)
