import json
import sys

from fastapi.testclient import TestClient

from serviceloom.core.config import Settings
from serviceloom.core.models import DigestRunResult
from serviceloom.services.digest import app as digest_app
from serviceloom.services.relay import app as relay_app


def build_relay_app(tmp_path, api_key=""):
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text(
        json.dumps(
            {
                "jobs": {
                    "python-version": {
                        "description": "python version",
                        "command": [sys.executable, "--version"],
                        "timeout_seconds": 10,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(
        _env_file=None,
        relay_workspace=tmp_path,
        relay_jobs_file=jobs_file,
        relay_api_key=api_key,
    )
    return relay_app.create_app(settings)


def test_relay_health(tmp_path):
    client = TestClient(build_relay_app(tmp_path))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["service"] == "relay"


def test_relay_requires_api_key(tmp_path):
    client = TestClient(build_relay_app(tmp_path, api_key="secret"))
    assert client.get("/jobs").status_code == 401
    assert client.get("/jobs", headers={"X-API-Key": "secret"}).status_code == 200


def test_relay_upload_download_flow(tmp_path):
    client = TestClient(build_relay_app(tmp_path))
    init = client.post("/uploads", json={"filename": "demo.txt", "total_chunks": 2})
    assert init.status_code == 201

    upload_id = init.json()["upload_id"]
    assert client.put(f"/uploads/{upload_id}/chunks/0", content=b"hello ").status_code == 200
    assert client.put(f"/uploads/{upload_id}/chunks/1", content=b"world").status_code == 200

    complete = client.post(f"/uploads/{upload_id}/complete")
    assert complete.status_code == 200
    assert complete.json()["path"] == "files/demo.txt"

    download = client.get("/files", params={"path": "files/demo.txt"})
    assert download.status_code == 200
    assert download.content == b"hello world"


def test_relay_rejects_path_escape(tmp_path):
    client = TestClient(build_relay_app(tmp_path))
    response = client.get("/files", params={"path": "../escape.txt"})
    assert response.status_code == 400


def test_relay_runs_allowlisted_job(tmp_path):
    client = TestClient(build_relay_app(tmp_path))
    jobs = client.get("/jobs").json()["jobs"]
    assert jobs[0]["name"] == "python-version"

    response = client.post("/jobs/python-version/run", json={})
    assert response.status_code == 200
    assert response.json()["returncode"] == 0


class FakeDigestService:
    def __init__(self):
        self.calls = []

    def run(self, since, until, recipients, dry_run=False):
        self.calls.append((since, until, recipients, dry_run))
        return DigestRunResult(
            since=since,
            until=until,
            processed=0,
            skipped=0,
            failed=0,
            sent=False,
            recipients=recipients,
            html="<html>ok</html>",
        )


def test_digest_dry_run_returns_html():
    app = digest_app.create_app(Settings(_env_file=None))
    service = FakeDigestService()
    app.dependency_overrides[digest_app.get_digest_service] = lambda: service

    response = TestClient(app).post(
        "/digest/run",
        json={"dry_run": True, "recipients": ["reader@example.com"]},
    )

    assert response.status_code == 200
    assert response.json()["html"] == "<html>ok</html>"
    assert service.calls[0][3] is True


def test_digest_requires_recipients_for_real_run():
    app = digest_app.create_app(Settings(_env_file=None))
    app.dependency_overrides[digest_app.get_digest_service] = lambda: FakeDigestService()

    response = TestClient(app).post("/digest/run", json={})

    assert response.status_code == 400


def test_digest_rejects_inverted_window():
    app = digest_app.create_app(Settings(_env_file=None))
    app.dependency_overrides[digest_app.get_digest_service] = lambda: FakeDigestService()

    response = TestClient(app).post(
        "/digest/run",
        json={
            "since": "2026-01-08T00:00:00Z",
            "until": "2026-01-01T00:00:00Z",
            "recipients": ["reader@example.com"],
        },
    )

    assert response.status_code == 400
