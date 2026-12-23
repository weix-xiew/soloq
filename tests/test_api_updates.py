from __future__ import annotations

from test_api_fixtures import *  # noqa: F403
from test_api_fixtures import TOOLS, UPDATE, refused


def test_state_at_the_start(client):
    data = client.get("/api/bootstrap").json()
    assert data["update"] == UPDATE and data["tools"] == TOOLS
    assert client.get("/api/update").json() == UPDATE


def test_actions(client, services):
    for action in ("check", "download", "install"):
        assert client.post("/api/update", json={"action": action}).json() == UPDATE
    assert [call[0] for call in services.app_update.calls if call[0] != "status"] == ["check", "download", "install"]
    refused(client.post("/api/update", json={"action": "remove"}), "invalid", 400)


def test_fetching_ffmpeg(client, services):
    assert client.post("/api/tools/ffmpeg").json()["busy"] is True
    assert services.tools.calls == [("install",)]
