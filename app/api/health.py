from fastapi import APIRouter

from app.api.dependencies import Data

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(data: Data) -> dict[str, str]:
    """Whether the API can reach the database; the container's health check."""
    await data.ping()
    return {"status": "ok"}
