from fastapi import APIRouter

from app.api.routes import auth, eval as eval_routes, health, profile

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(eval_routes.router)
