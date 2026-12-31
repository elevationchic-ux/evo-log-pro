from fastapi import APIRouter, Depends
from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db

router = APIRouter()

@router.get("/public-status")
def get_public_system_status(db: Session = Depends(get_db)):
    """Public status derived from real probes; no invented SLA or uptime."""
    try:
        db.execute(text("SELECT 1"))
        database_status = "OPERATIONAL"
    except Exception:
        database_status = "DEGRADED"

    platform_status = "OPERATIONAL" if database_status == "OPERATIONAL" else "DEGRADED"
    return {
        "status": platform_status,
        "platform_name": "EVO-LOG SaaS Platform",
        "sla_target": None,
        "current_uptime_percentage": None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "services": [
            {"name": "API Core Engine", "status": "OPERATIONAL"},
            {"name": "Database", "status": database_status},
        ],
        "incident_history": None,
    }
