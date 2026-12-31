import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.routers.v1.status import get_public_system_status


class _StatusDb:
    def __init__(self, fail=False):
        self.fail = fail

    def execute(self, _statement):
        if self.fail:
            raise SQLAlchemyError("database unavailable")
        return object()


def test_public_status_reports_database_without_inventing_metrics():
    online = get_public_system_status(db=_StatusDb())
    assert online["status"] == "OPERATIONAL"
    assert online["sla_target"] is None
    assert online["current_uptime_percentage"] is None
    assert online["incident_history"] is None
    assert online["services"][1]["status"] == "OPERATIONAL"

    offline = get_public_system_status(db=_StatusDb(fail=True))
    assert offline["status"] == "DEGRADED"
    assert offline["services"][1]["status"] == "DEGRADED"


@pytest.mark.parametrize("method,path", [
    ("get", "/api/v1/webhooks/chatops/logs"),
    ("post", "/api/v1/chatops/simulate"),
])
def test_chatops_operational_routes_require_authentication(unauthenticated, method, path):
    response = getattr(unauthenticated, method)(path, json={"sender": "test", "message": "test"})
    assert response.status_code == 401


@pytest.mark.parametrize("path", [
    "/api/v1/real-customs/camcis/export-edi/DUM-ANONYMOUS",
    "/api/v1/real-customs/guce/formalites/DOSSIER-ANONYMOUS",
])
def test_real_customs_external_connectors_require_authentication(unauthenticated, path):
    response = unauthenticated.get(path)
    assert response.status_code == 401
