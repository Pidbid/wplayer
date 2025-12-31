# 负责DLNA投屏控制与会话调用。

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Callable, Optional

import aiohttp

from .device_discovery import DeviceInfo


@dataclass
class CastResult:
    success: bool
    error: Optional[str] = None


@dataclass
class CastAttempt:
    success: bool
    mode: str
    url: Optional[str] = None
    error: Optional[str] = None


class CastError(Exception):
    pass


class CastController:
    def __init__(self) -> None:
        self._session: Optional[aiohttp.ClientSession] = None

    async def ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def play(self, device: DeviceInfo, url: str) -> CastResult:
        try:
            await self._set_av_transport_uri(device, url)
            await self._send_action(device, "Play", {"Speed": "1"})
            return CastResult(success=True)
        except CastError as exc:
            return CastResult(success=False, error=str(exc))

    async def play_with_fallback(
        self,
        device: DeviceInfo,
        direct_url: str,
        transcode_factory: Callable[[], str],
    ) -> CastAttempt:
        direct = await self.play(device, direct_url)
        if direct.success:
            return CastAttempt(success=True, mode="direct", url=direct_url)

        transcode_url = transcode_factory()
        transcode = await self.play(device, transcode_url)
        if transcode.success:
            return CastAttempt(success=True, mode="transcode", url=transcode_url)
        return CastAttempt(success=False, mode="transcode", error=transcode.error)

    async def stop(self, device: DeviceInfo) -> CastResult:
        try:
            await self._send_action(device, "Stop", {})
            return CastResult(success=True)
        except CastError as exc:
            return CastResult(success=False, error=str(exc))

    async def _set_av_transport_uri(self, device: DeviceInfo, url: str) -> None:
        await self._send_action(device, "SetAVTransportURI", {"CurrentURI": url, "CurrentURIMetaData": ""})

    async def _send_action(self, device: DeviceInfo, action: str, payload: dict) -> None:
        session = await self.ensure_session()
        service = device.service_type
        body = _soap_envelope(action, service, payload)
        headers = {
            "Content-Type": "text/xml; charset=\"utf-8\"",
            "SOAPACTION": f"\"{service}#{action}\"",
        }

        try:
            async with session.post(device.control_url, data=body, headers=headers, timeout=5) as resp:
                if resp.status >= 400:
                    text = await resp.text()
                    raise CastError(f"DLNA错误 {resp.status}: {text[:200]}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise CastError(f"DLNA请求失败: {exc}")


def _soap_envelope(action: str, service: str, payload: dict) -> str:
    args = "".join(f"<{k}>{v}</{k}>" for k, v in payload.items())
    return (
        "<?xml version=\"1.0\"?>"
        "<s:Envelope xmlns:s=\"http://schemas.xmlsoap.org/soap/envelope/\" "
        "s:encodingStyle=\"http://schemas.xmlsoap.org/soap/encoding/\">"
        "<s:Body>"
        f"<u:{action} xmlns:u=\"{service}\">"
        "<InstanceID>0</InstanceID>"
        f"{args}"
        f"</u:{action}>"
        "</s:Body>"
        "</s:Envelope>"
    )
