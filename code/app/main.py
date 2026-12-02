import asyncio
import logging
from contextlib import asynccontextmanager
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path
from sqlalchemy import select, func

from app import __version__
from app.api import health
from app.api.v1.routes import router as api_v1_router
from app.config import get_settings
from app.core.logging import setup_logging
from app.db.migrate import upgrade_head
from app.db.session import dispose_engine, get_engine, get_sessionmaker
from app.db.models import Rule, Chat, ForwardLog, Job

log = logging.getLogger("app")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "web" / "templates"))

@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    setup_logging(s.log_level, s.log_json)
    log.info("starting tg-forwarder v%s env=%s", __version__, s.env)
    await asyncio.to_thread(upgrade_head)
    get_engine()
    log.info("database ready")
    yield
    log.info("shutting down gracefully")
    await dispose_engine()

def create_app() -> FastAPI:
    app = FastAPI(title="TG Forwarder Dashboard", version=__version__, lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(api_v1_router, prefix="/api/v1")

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request, error: int = 0):
        return templates.TemplateResponse(request=request, name="login.html", context={"error": error})

    @app.get("/dashboard", response_class=HTMLResponse)
    async def dashboard(request: Request):
        if request.cookies.get("admin_session") != "authenticated":
            return RedirectResponse(url="/login", status_code=303)
        
        Session = get_sessionmaker()
        async with Session() as session:
            rules = (await session.execute(select(Rule).order_by(Rule.id))).scalars().all()
            chats = (await session.execute(select(Chat).order_by(Chat.title))).scalars().all()
            logs = (await session.execute(select(ForwardLog).order_by(ForwardLog.id.desc()).limit(10))).scalars().all()
            
            rules_cnt = len(rules)
            chats_cnt = len(chats)
            success_cnt = (await session.execute(select(func.count(ForwardLog.id)).where(ForwardLog.status == "success"))).scalar() or 0
            dupes_cnt = (await session.execute(select(func.count(ForwardLog.id)).where(ForwardLog.status == "skipped_dupe"))).scalar() or 0
            pending_cnt = (await session.execute(select(func.count(Job.id)).where(Job.status == "pending"))).scalar() or 0

        stats = {
            "rules": rules_cnt, "chats": chats_cnt, "forwarded": success_cnt,
            "duplicates": dupes_cnt, "pending": pending_cnt
        }

        return templates.TemplateResponse(request=request, name="index.html", context={
            "stats": stats, "rules": rules, "chats": chats, "logs": logs
        })

    @app.get("/")
    async def root():
        return RedirectResponse(url="/dashboard")

    return app

app = create_app()

if __name__ == "__main__":
    s = get_settings()
    uvicorn.run("app.main:app", host=s.api_host, port=s.api_port, log_level="warning")
