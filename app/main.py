import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import telegram, health
from app.core.config import settings
from app.core.database import init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up AI Career Assistant...")
    await init_db()
    yield
    logger.info("Shutting down...")


app = FastAPI(
    title="AI Career Assistant",
    description="Telegram-based AI career assistant with resume generation and job tracking",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/health", tags=["health"])
app.include_router(telegram.router, prefix="/webhook", tags=["telegram"])


@app.get("/")
async def root():
    return {
        "status": "running",
        "app": "AI Career Assistant",
        "docs": "/docs",
    }
