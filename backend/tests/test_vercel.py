"""Vercel deployment tests (V2 to V5)."""

import importlib
import json
from pathlib import Path
import sys
import tempfile

from fastapi.testclient import TestClient
import pytest

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


@pytest.fixture
def vercel_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Import main.py with fake settings and the temp folder pointed at tmp_path."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("MODEL", "groq:openai/gpt-oss-20b")
    monkeypatch.setenv("GROQ_API_KEY", "fake-test-key-do-not-use")
    monkeypatch.setenv("STORE_TODAY", "2026-12-21")
    # A copied .env can hold the local path. main.py must override it.
    monkeypatch.setenv("DB_PATH", "db/must-not-be-used.db")
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://shop.example/")
    monkeypatch.delitem(sys.modules, "main", raising=False)
    yield importlib.import_module("main")
    sys.modules.pop("main", None)


def test_V2_V3_main_exposes_app_and_writes_to_temp(vercel_main, tmp_path: Path) -> None:
    """V2, V3: main.app answers requests and keeps its database and log in the temp folder."""
    client = TestClient(vercel_main.app)
    assert client.get("/api/health").json() == {"status": "ok"}
    client.post("/api/login", json={"customer_id": "C-101", "last4": "0000"})
    assert (tmp_path / "quickbasket.db").exists()
    assert (tmp_path / "copilot.jsonl").exists()


def test_V4_cors_accepts_origin_set_with_trailing_slash(vercel_main) -> None:
    """V4: FRONTEND_ORIGIN pasted with a trailing slash still matches the browser's origin."""
    resp = TestClient(vercel_main.app).get("/api/health", headers={"Origin": "https://shop.example"})
    assert resp.headers["access-control-allow-origin"] == "https://shop.example"


@pytest.mark.parametrize("page", ["index.html", "staff.html"])
def test_V4_pages_use_backend_url(page: str) -> None:
    """V4: Both pages load config.js and read BACKEND_URL from it."""
    html = (FRONTEND / page).read_text(encoding="utf-8")
    assert '<script src="config.js"></script>' in html
    assert "window.BACKEND_URL" in html


def test_V4_V5_vercel_build_settings() -> None:
    """V4, V5: The build requires BACKEND_URL and /staff works without .html."""
    config = json.loads((FRONTEND / "vercel.json").read_text(encoding="utf-8"))
    assert "BACKEND_URL:?" in config["buildCommand"]
    assert len(config["buildCommand"]) <= 256  # Vercel's limit
    assert config["cleanUrls"] is True
