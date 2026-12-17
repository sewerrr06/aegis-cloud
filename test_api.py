import secrets
import time

import httpx
import pytest


@pytest.fixture
def service():
    http = httpx.Client(base_url="http://127.0.0.1:8765", timeout=10)
    yield http
    http.close()


def test_workspace(service):
    post, get = service.post, service.get
    name = "qa-" + secrets.token_hex(5)
    login = dict(space=name, password=secrets.token_urlsafe(), create=True)
    assert post("/api/login", json=login).status_code == 200
    base = "/api/v1/workspaces/" + name
    assert get(base + "/dashboard").json()["history"][-1]["count"] == 53
    assert get("/api/v1/workspaces/demo/jobs").status_code == 403

    def wait(job):
        for _ in range(60):
            r = get(base + "/jobs/" + job).json()
            if r["status"] == "COMPLETED":
                return r["result"]["snapshot"]
            time.sleep(0.2)
        raise AssertionError(r)

    job = post(base + "/scans", json=dict(seq=30)).json()["id"]
    assert wait(job) == 31
    assert len(get(base + "/snapshots/31/graph").json()["collectors"]) == 5
    raw = "version: 1\nservices:\n  x:\n    resource: ecs:checkout-api\n    dependencies:\n      - {target: 'rds:catalog-db', required: true}"
    assert (
        wait(post(base + "/import", json=dict(seq=31, declaration=raw)).json()["id"])
        == 32
    )
    assert len(get(base + "/snapshots/32/graph").json()["changes"]) == 1
    assert (
        post(base + "/import", json=dict(seq=31, declaration="!bad")).status_code == 422
    )
    code = post(base + "/members/invite?role=VIEWER", json={}).json()
    assert post("/api/join", json=code).status_code == 200
    assert post("/api/join", json=code).status_code == 403
    assert post(base + "/scans", json=dict(seq=1)).status_code == 403
    assert post("/api/logout", json={}).status_code == 200
    assert get(base + "/jobs").status_code == 401
    assert post("/api/login", json={**login, "create": False}).status_code == 200
    assert len(get(base + "/snapshots").json()) == 32
