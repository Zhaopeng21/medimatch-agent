from fastapi import APIRouter

from medimatch.api.v1 import (
    admin,
    chat,
    favourites,
    feedback,
    medicines,
    users,
)


api_router = APIRouter(prefix="/api/v1")

api_router.include_router(admin.router)
api_router.include_router(chat.router)
api_router.include_router(favourites.router)
api_router.include_router(feedback.router)
api_router.include_router(medicines.router)
api_router.include_router(users.router)
