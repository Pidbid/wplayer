# 提供HTTP API入口与投屏编排逻辑。

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from .cast_controller import CastController

from .config import is_http_url, load_config
from .device_discovery import DeviceDiscovery, DeviceRegistry, DeviceInfo
from .media_proxy import MediaProxy
from .playlist_store import PlaylistError, load_playlist, save_playlist
from .transcode import TranscodeManager


@dataclass
class CastSession:
    session_id: str
    device_id: str
    url: str
    mode: str
    status: str
    transcode_job: Optional[str] = None


config = load_config()
registry = DeviceRegistry()
discovery = DeviceDiscovery(registry)
controller = CastController()
proxy = MediaProxy(config)
transcoder = TranscodeManager(config)

app = FastAPI(title="WPlayer")
app.include_router(proxy.router)
app.mount("/media/hls", StaticFiles(directory=transcoder.hls_root()), name="hls")
app.mount("/web", StaticFiles(directory="web", html=True), name="web")

_sessions: Dict[str, CastSession] = {}
_playlist_path = Path(config.playlist_path)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/devices")
async def list_devices(refresh: bool = True) -> dict:
    if refresh:
        await discovery.discover()
    devices = [
        {"id": device.id, "name": device.name, "addr": device.addr}
        for device in registry.all()
    ]
    return {"code": 0, "data": devices}


@app.get("/playlist")
async def get_playlist() -> dict:
    try:
        data = load_playlist(_playlist_path)
    except PlaylistError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"code": 0, "data": data}


@app.post("/playlist")
async def update_playlist(
    data: Any = Body(...),
    key: Optional[str] = Query(default=None),
) -> dict:
    if not config.playlist_key or not key or key != config.playlist_key:
        raise HTTPException(status_code=403, detail="无效的编辑密钥")
    try:
        save_playlist(_playlist_path, data)
    except PlaylistError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"code": 0, "data": {"saved": True}}


@app.post("/cast")
async def cast(device_id: str, url: str, mode: str = "direct") -> dict:
    device = _get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    if not is_http_url(url):
        raise HTTPException(status_code=400, detail="仅支持 http/https URL")
    if not config.allow_loopback and _is_loopback_url(url):
        raise HTTPException(status_code=400, detail="禁止访问回环地址")

    if mode not in {"direct", "transcode"}:
        raise HTTPException(status_code=400, detail="mode 仅支持 direct/transcode")

    play_url = url
    transcode_job = None
    if mode == "direct":
        proxy_url = proxy.proxy_url(url).url
        attempt = await controller.play_with_fallback(
            device,
            proxy_url,
            lambda: transcoder.start(url),
        )
        if not attempt.success:
            raise HTTPException(status_code=502, detail=f"投屏失败: {attempt.error}")
        play_url = attempt.url or proxy_url
        mode = attempt.mode
        if mode == "transcode":
            transcode_job = play_url.split("/")[-2]
    else:
        play_url = transcoder.start(url)
        transcode_job = play_url.split("/")[-2]
        result = await controller.play(device, play_url)
        if not result.success:
            raise HTTPException(status_code=502, detail=f"投屏失败: {result.error}")

    session_id = _new_session_id(device_id)
    _sessions[session_id] = CastSession(
        session_id=session_id,
        device_id=device_id,
        url=url,
        mode=mode,
        status="playing",
        transcode_job=transcode_job,
    )

    return {"code": 0, "data": {"session_id": session_id, "mode": mode}}


@app.post("/stop")
async def stop(session_id: str) -> dict:
    session = _sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")

    device = _get_device(session.device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    result = await controller.stop(device)
    if not result.success:
        raise HTTPException(status_code=502, detail=f"停止失败: {result.error}")

    if session.transcode_job:
        transcoder.stop(session.transcode_job)
    session.status = "stopped"
    return {"code": 0, "data": {"stopped": True}}


def _get_device(device_id: str) -> Optional[DeviceInfo]:
    for device in registry.all():
        if device.id == device_id:
            return device
    return None


def _new_session_id(device_id: str) -> str:
    return f"{device_id}-{len(_sessions) + 1}"


def _is_loopback_url(url: str) -> bool:
    host = urlparse(url).hostname or ""
    return host in {"localhost", "0.0.0.0", "::1"}
