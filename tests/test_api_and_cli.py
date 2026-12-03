from fastapi.testclient import TestClient

from conftest import CONFIG
from techdocs.api.app import create_app
from techdocs.cli import main


def test_health_and_stages(settings, tmp_path):
    client = TestClient(create_app(settings, upload_dir=tmp_path / "uploads"))

    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["llm"] == "recorded"

    stages = client.get("/api/stages").json()
    assert {"group": "query", "name": "embeddings", "mode": "mock"}.items() <= next(
        s for s in stages if s["name"] == "embeddings"
    ).items()


def test_upload_without_recording_returns_clear_error(settings, tmp_path, pump_pdf):
    client = TestClient(create_app(settings, upload_dir=tmp_path / "uploads"))
    with pump_pdf.open("rb") as handle:
        response = client.post(
            "/api/documents", files={"file": ("pump.pdf", handle, "application/pdf")}
        )
    assert response.status_code == 422
    assert "--record" in response.json()["detail"]


def test_cli_lists_stages(capsys):
    assert main(["stages", "--config", str(CONFIG)]) == 0
    out = capsys.readouterr().out
    assert "grounding" in out and "real" in out and "mock" in out


def test_read_only_refuses_uploads_and_serves_the_web_app(settings, tmp_path, pump_pdf):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<h1>demo</h1>", encoding="utf-8")
    client = TestClient(
        create_app(settings, upload_dir=tmp_path / "up", web_dir=web, read_only=True)
    )

    with pump_pdf.open("rb") as handle:
        response = client.post("/api/documents", files={"file": ("p.pdf", handle)})
    assert response.status_code == 403
    assert client.get("/").text == "<h1>demo</h1>"
    assert client.get("/api/health").json()["read_only"] is True
    assert client.get("/api/evaluation").status_code == 404


def test_upload_refuses_a_file_that_is_not_a_pdf(settings, tmp_path):
    client = TestClient(create_app(settings, upload_dir=tmp_path / "uploads"))
    response = client.post("/api/documents", files={"file": ("notes.pdf", b"plain text")})
    assert response.status_code == 415
    assert not (tmp_path / "uploads").exists()


def test_upload_refuses_a_file_over_the_size_limit(settings, tmp_path, pump_pdf, monkeypatch):
    import techdocs.api.app as app_module

    monkeypatch.setattr(app_module, "MAX_UPLOAD_BYTES", 100)
    client = TestClient(create_app(settings, upload_dir=tmp_path / "uploads"))
    with pump_pdf.open("rb") as handle:
        response = client.post("/api/documents", files={"file": ("pump.pdf", handle)})
    assert response.status_code == 413
    assert not (tmp_path / "uploads").exists()


def test_upload_keeps_only_the_base_name(settings, tmp_path, pump_pdf):
    client = TestClient(create_app(settings, upload_dir=tmp_path / "uploads"))
    with pump_pdf.open("rb") as handle:
        client.post("/api/documents", files={"file": ("../../evil.txt", handle)})
    assert [p.name for p in (tmp_path / "uploads").iterdir()] == ["evil.pdf"]


def test_status_reports_each_part_and_the_worst_state(settings, tmp_path, fake_llm, pump_pdf):
    from techdocs.pipeline import Pipeline, build_services

    empty = TestClient(create_app(settings, upload_dir=tmp_path / "up", read_only=True)).get(
        "/api/status"
    )
    checks = {c["key"]: c for c in empty.json()["checks"]}
    assert empty.json()["state"] == "warn"  # an empty graph
    assert checks["store"]["state"] == "warn"
    assert checks["uploads"]["state"] == "off"
    assert checks["llm"]["state"] == "replay"
    assert checks["benchmark"]["state"] == "off"

    services = build_services(settings, llm=fake_llm)
    Pipeline(settings, services).run(pump_pdf)
    services.store.close()
    pump_pdf.unlink()
    status = TestClient(create_app(settings, upload_dir=tmp_path / "up")).get("/api/status")
    checks = {c["key"]: c for c in status.json()["checks"]}
    assert checks["store"]["state"] == "live"
    assert checks["files"]["state"] == "warn"
    assert "pump.pdf" in checks["files"]["detail"] and str(tmp_path) not in str(status.json())
    assert checks["uploads"]["state"] == "live"


def test_a_failing_check_is_reported_not_raised(settings, tmp_path, monkeypatch):
    from techdocs.graph.store import GraphStore

    def broken(self):
        raise OSError("disk at /secret/path")

    monkeypatch.setattr(GraphStore, "stats", broken)
    status = TestClient(create_app(settings, upload_dir=tmp_path / "up")).get("/api/status")
    store = next(c for c in status.json()["checks"] if c["key"] == "store")
    assert status.json()["state"] == "down"
    assert (store["state"], store["detail"]) == ("down", "check failed: OSError")
