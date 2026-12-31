import pytest


@pytest.mark.parametrize("path", [
    "/api/v1/real-customs/camcis/export-edi/DUM-ANONYMOUS",
    "/api/v1/real-customs/guce/formalites/DOSSIER-ANONYMOUS",
])
def test_real_customs_external_connectors_require_authentication(unauthenticated, path):
    response = unauthenticated.get(path)
    assert response.status_code == 401
