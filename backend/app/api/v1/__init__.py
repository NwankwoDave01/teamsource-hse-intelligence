from fastapi import APIRouter

from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import auth_router, org_router, site_router, user_router
from app.api.v1.capa import router as capa_router
from app.api.v1.hazards import router as hazards_router
from app.api.v1.incidents import router as incidents_router
from app.api.v1.inspections import router as inspections_router
from app.api.v1.notifications import router as notifications_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth_router)
api_v1_router.include_router(org_router)
api_v1_router.include_router(site_router)
api_v1_router.include_router(user_router)
api_v1_router.include_router(incidents_router)
api_v1_router.include_router(hazards_router)
api_v1_router.include_router(inspections_router)
api_v1_router.include_router(capa_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(analytics_router)
