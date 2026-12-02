import time
from fastapi import APIRouter, Response
from sqlalchemy import text
from app import __version__
from app.db.session import get_engine

router = APIRouter()
_started = time.monotonic()

@router.get("/health")
async def health(response: Response) -> dict:
    db_ok = True
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    if not db_ok:
        response.status_code = 503
    return {
        "status": "ok" if db_ok else "degraded",
        "db": "ok" if db_ok else "down",
        "version": __version__,
        "uptime_s": int(time.monotonic() - _started),
    }
