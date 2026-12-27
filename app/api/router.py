from fastapi import APIRouter

from app.api.routes import (
    auth,
    cart,
    chat,
    eval as eval_routes,
    health,
    intelligence,
    orders,
    profile,
    restaurants,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(eval_routes.router)
api_router.include_router(restaurants.router)
api_router.include_router(cart.router)
api_router.include_router(orders.router)
api_router.include_router(intelligence.router)
api_router.include_router(chat.router)
