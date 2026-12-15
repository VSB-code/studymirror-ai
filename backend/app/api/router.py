from fastapi import APIRouter

from app.api.v1 import analytics, auth, chat, documents, quiz, revision

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(documents.router)
api_router.include_router(chat.router)
api_router.include_router(quiz.router)
api_router.include_router(analytics.router)
api_router.include_router(revision.router)
