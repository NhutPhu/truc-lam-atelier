"""Security tests for Option 1 Admin Device Gate (HttpOnly HMAC cookie + 404 stealth mode + device revocation)."""
from __future__ import annotations

import pathlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.auth import ADMIN_DEVICE_COOKIE, create_admin_token
from backend.config import get_settings
from backend.database import Base, get_db
from backend.main import create_app
from backend.routers import admin as admin_router
from backend.seed import seed_database


@pytest.fixture()
def gated_env(tmp_path, monkeypatch):
    db_file = tmp_path / "device_gate.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        seed_database(db)

    monkeypatch.setenv("ADMIN_PASSWORD", "truclam2026")
    monkeypatch.setenv("ADMIN_DEVICE_KEY", "super-secret-device-key-2026-neptre")
    get_settings.cache_clear()
    admin_router.login_rate_limiter.reset()

    app = create_app(init_lifespan=False)

    def override_get_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, monkeypatch

    get_settings.cache_clear()


def test_admin_device_gate_blocks_unauthorized_devices_with_404_and_authorizes_via_httponly_cookie(gated_env):
    client, monkeypatch = gated_env

    # 1. Stranger without device cookie gets 404 on /admin.html, /api/admin/login, and /api/admin/stats (even with stolen token!)
    assert client.get("/admin.html").status_code == 404
    assert client.post("/api/admin/login", json={"username": "admin", "password": "truclam2026"}).status_code == 404
    stolen_tok = create_admin_token(username="admin")
    assert client.get("/api/admin/stats", headers={"Authorization": f"Bearer {stolen_tok}"}).status_code == 404

    # 2. Wrong activation key returns stealth 404
    assert client.get("/api/admin/device-auth?key=wrong-key", follow_redirects=False).status_code == 404

    # 3. Forged cookie returns 404
    client.cookies.set(ADMIN_DEVICE_COOKIE, "v1.9999999999.forgedsignature")
    assert client.get("/admin.html").status_code == 404
    client.cookies.clear()

    # 4. Valid one-time activation link sets HttpOnly Strict cookie and redirects to /admin.html
    act = client.get("/api/admin/device-auth?key=super-secret-device-key-2026-neptre", follow_redirects=False)
    assert act.status_code == 302
    assert act.headers["location"] == "/admin.html"
    set_cookie_hdr = act.headers.get("set-cookie", "")
    assert ADMIN_DEVICE_COOKIE in set_cookie_hdr
    assert "httponly" in set_cookie_hdr.lower()
    assert "samesite=strict" in set_cookie_hdr.lower()

    # 5. Authorized device can now open /admin.html, log in, and read /api/admin/stats
    assert client.get("/admin.html").status_code == 200
    login = client.post("/api/admin/login", json={"username": "admin", "password": "truclam2026"})
    assert login.status_code == 200
    tok = login.json()["token"]
    assert client.get("/api/admin/stats", headers={"Authorization": f"Bearer {tok}"}).status_code == 200

    # 6. Revoking this device immediately locks it back to 404
    rev = client.post("/api/admin/device-revoke")
    assert rev.status_code == 200
    assert client.get("/admin.html").status_code == 404
    assert client.post("/api/admin/login", json={"username": "admin", "password": "truclam2026"}).status_code == 404

    # 7. Rotating ADMIN_DEVICE_KEY invalidates any previously issued cookie immediately
    act2 = client.get("/api/admin/device-auth?key=super-secret-device-key-2026-neptre", follow_redirects=False)
    assert act2.status_code == 302
    assert client.get("/admin.html").status_code == 200

    monkeypatch.setenv("ADMIN_DEVICE_KEY", "rotated-new-device-key-999999")
    get_settings.cache_clear()
    assert client.get("/admin.html").status_code == 404


def test_public_footer_does_not_expose_admin_link():
    ui_js = pathlib.Path("js/ui.js").read_text(encoding="utf-8")
    assert 'href="admin.html"' not in ui_js
