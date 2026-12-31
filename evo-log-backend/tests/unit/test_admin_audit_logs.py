from datetime import datetime

from app.models.audit import AuditLog
from app.models.tenant import Company


def test_admin_audit_logs_requires_authentication(unauthenticated):
    response = unauthenticated.get("/api/v1/admin/audit-logs")
    assert response.status_code == 401


def test_admin_audit_logs_does_not_invent_missing_values(client, db):
    company = Company(code="AUDIT-REAL", nom="Audit real")
    db.add(company)
    db.flush()
    db.add(AuditLog(
        company_id=company.id,
        method="GET",
        url="/api/v1/test",
        status_code=None,
        client_host=None,
        process_time=None,
        timestamp=datetime(2026, 12, 31, 1, 0, 0),
        user_id=None,
    ))
    db.commit()

    response = client.get("/api/v1/admin/audit-logs")
    assert response.status_code == 200
    log = next(
        item for item in response.json()["items"]
        if item["resource"] == "/api/v1/test"
    )
    assert log["ip"] is None
    assert log["user_email"] is None
    assert log["status"] == "UNKNOWN"
    assert "0.05s" not in log["details"]
