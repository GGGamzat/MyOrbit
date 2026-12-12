from fastapi import APIRouter

from app.interests import INTERESTS
from app.schemas import InterestOut

router = APIRouter(prefix="/api", tags=["interests"])


@router.get("/interests", response_model=list[InterestOut])
async def list_interests():
    return INTERESTS