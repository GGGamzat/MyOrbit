from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.deps import close_http_client
from app.errors import register_exception_handlers
from app.routers import adaptation, calendar, dice, habits, health, horoscope, interests, news, profile, tarot, today


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await close_http_client()  # общий HTTP-клиент для лент закрываем при остановке


app = FastAPI(title="Личный календарь и новости: API", version="0.5.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(health.router)
app.include_router(today.router)
app.include_router(interests.router)
app.include_router(profile.router)
app.include_router(habits.router)
app.include_router(calendar.router)
app.include_router(horoscope.router)
app.include_router(tarot.router)
app.include_router(dice.router)
app.include_router(news.router)
app.include_router(adaptation.router)