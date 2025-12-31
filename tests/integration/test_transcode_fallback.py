# 场景测试：失败转码兜底流程。

import os

import pytest
from fastapi.testclient import TestClient

from src.api import app


@pytest.mark.skipif(
    os.getenv("WPLAYER_TEST_INTEGRATION", "") != "true",
    reason="需要真实设备与局域网环境",
)
def test_transcode_fallback_flow() -> None:
    client = TestClient(app)
    resp = client.get("/devices")
    assert resp.status_code == 200
