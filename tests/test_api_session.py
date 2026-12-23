"""Who gets in, and how the interface is served."""

from __future__ import annotations

import pytest
from test_api_fixtures import *  # noqa: F403

from soloq.api.app import create_app


@pytest.mark.parametrize("path", ["/api/bootstrap", "/api/events", "/media/1", "/covers/ab", "/", "/assets/index-abc123.js"])
def test_nothing_without_the_cookie(stranger, path):
    assert stranger.get(path).status_code == 403


def test_api_refusals_are_json(stranger):
    refused(stranger.get("/api/bootstrap"), "invalid", 403)


def test_signing_in(stranger, session):
    response = stranger.get("/?k=right-token")
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Domain" not in cookie
    assert stranger.get("/api/bootstrap").status_code == 200


@pytest.mark.parametrize("key", ["wrong", "", "right-toke", "ž"])
def test_wrong_token(stranger, key):
    response = stranger.get("/", params={"k": key})
    assert response.status_code == 403
    assert "set-cookie" not in response.headers


def test_wrong_cookie(stranger, session):
    stranger.cookies.set(session.cookie, "wrong")
    assert stranger.get("/api/bootstrap").status_code == 403


@pytest.mark.parametrize("host", ["evil.example:8700", "localhost:8700", "127.0.0.1", "127.0.0.1:8701"])
def test_foreign_host(client, host):
    assert client.get("/api/bootstrap", headers={"Host": host}).status_code == 403
    assert client.get("/?k=right-token", headers={"Host": host}).status_code == 403


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://127.0.0.1:8701", "http://localhost:8700"])
def test_foreign_origin(client, services, origin):
    assert client.post("/api/history/clear", headers={"Origin": origin}).status_code == 403
    assert services.events.sent == []


def test_own_origin(client, session):
    assert client.post("/api/history/clear", json={}, headers={"Origin": session.origin}).status_code == 200


@pytest.mark.parametrize("path", ["/", "/api/bootstrap", "/api/nothing", "/covers/zz"])
def test_security_headers(client, path):
    headers = client.get(path).headers
    policy = headers["content-security-policy"]
    assert "default-src 'self'" in policy and "object-src 'none'" in policy and "frame-ancestors 'none'" in policy
    assert "script-src" not in policy and "unsafe-eval" not in policy
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"


def test_interface(client):
    page = client.get("/")
    assert page.status_code == 200 and "SoloQ" in page.text
    assert page.headers["cache-control"] == "no-cache"
    script = client.get("/assets/index-abc123.js")
    assert script.headers["content-type"].startswith("text/javascript")
    assert "immutable" in script.headers["cache-control"]


@pytest.mark.parametrize("path", ["/nothing.js", "/../library.db", "/..%2flibrary.db", "/assets/..%5c..%5clibrary.db", "/C:/Windows/win.ini"])
def test_no_other_files(client, path):
    refused(client.get(path), "not_found", 404)


def test_interface_not_built(services, session, shell, tmp_path):
    from starlette.testclient import TestClient

    with TestClient(create_app(services, session, shell, tmp_path / "none"), base_url=session.origin) as client:
        client.cookies.set(session.cookie, session.token)
        response = client.get("/")
    assert response.status_code == 503
    assert "not been built" in response.text
