import csv
import io
from fastapi import APIRouter, Depends, HTTPException, Request, Response, Form
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy import select, delete, func
from app.db.session import get_sessionmaker
from app.db.models import Rule, Chat, ForwardLog, Job, User, RuleSource, RuleDestination, RuleFilter, RuleTransform
from app.config import get_settings

router = APIRouter()

def check_auth(request: Request) -> bool:
    return request.cookies.get("admin_session") == "authenticated"

@router.post("/login")
async def login(response: Response, password: str = Form(...)):
    s = get_settings()
    if password == s.admin_password:
        res = RedirectResponse(url="/dashboard", status_code=303)
        res.set_cookie(key="admin_session", value="authenticated", httponly=True)
        return res
    return RedirectResponse(url="/login?error=1", status_code=303)

@router.get("/logout")
async def logout():
    res = RedirectResponse(url="/login", status_code=303)
    res.delete_cookie("admin_session")
    return res

@router.get("/stats")
async def get_stats():
    Session = get_sessionmaker()
    async with Session() as session:
        rules_cnt = (await session.execute(select(func.count(Rule.id)))).scalar() or 0
        chats_cnt = (await session.execute(select(func.count(Chat.id)))).scalar() or 0
        success_cnt = (await session.execute(select(func.count(ForwardLog.id)).where(ForwardLog.status == "success"))).scalar() or 0
        failed_cnt = (await session.execute(select(func.count(ForwardLog.id)).where(ForwardLog.status == "failed"))).scalar() or 0
        dupes_cnt = (await session.execute(select(func.count(ForwardLog.id)).where(ForwardLog.status == "skipped_dupe"))).scalar() or 0
        pending_cnt = (await session.execute(select(func.count(Job.id)).where(Job.status == "pending"))).scalar() or 0

    return {
        "rules": rules_cnt, "chats": chats_cnt, "forwarded": success_cnt,
        "failed": failed_cnt, "duplicates": dupes_cnt, "pending": pending_cnt
    }

@router.post("/rules/create")
async def create_rule(
    name: str = Form(...),
    src_chat_id: int = Form(...),
    dst_chat_id: int = Form(...),
    mode: str = Form("copy"),
    delay_seconds: int = Form(0)
):
    Session = get_sessionmaker()
    async with Session() as session:
        rule = Rule(owner_id=1, name=name, enabled=True, mode=mode, delay_seconds=delay_seconds)
        session.add(rule)
        await session.flush()
        session.add(RuleSource(rule_id=rule.id, chat_id=src_chat_id))
        session.add(RuleDestination(rule_id=rule.id, chat_id=dst_chat_id))
        await session.commit()
    return RedirectResponse(url="/dashboard", status_code=303)

@router.post("/rules/{rule_id}/toggle")
async def toggle_rule(rule_id: int):
    Session = get_sessionmaker()
    async with Session() as session:
        r = (await session.execute(select(Rule).where(Rule.id == rule_id))).scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Rule not found")
        r.enabled = not r.enabled
        await session.commit()
        return {"status": "ok", "enabled": r.enabled}

@router.delete("/rules/{rule_id}")
async def delete_rule(rule_id: int):
    Session = get_sessionmaker()
    async with Session() as session:
        res = await session.execute(delete(Rule).where(Rule.id == rule_id))
        await session.commit()
        return {"status": "ok", "deleted": bool(res.rowcount)}

@router.get("/logs/export")
async def export_logs_csv():
    Session = get_sessionmaker()
    async with Session() as session:
        logs = (await session.execute(select(ForwardLog).order_by(ForwardLog.id.desc()).limit(500))).scalars().all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Rule ID", "Status", "Source Chat ID", "Dest Chat ID", "Latency (ms)", "Timestamp"])
    for l in logs:
        writer.writerow([l.id, l.rule_id, l.status, l.src_chat_id, l.dst_chat_id, l.latency_ms or 0, l.ts])
    
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=forward_logs.csv"}
    )
