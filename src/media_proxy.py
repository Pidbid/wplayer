# 负责m3u8代理与内容重写。

from __future__ import annotations

from dataclasses import dataclass
from typing import AsyncIterator
from urllib.parse import urljoin, urlparse, quote

import aiohttp
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from .config import AppConfig, build_public_base_url, is_http_url


@dataclass
class ProxyResult:
    url: str


class MediaProxy:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self.router = APIRouter()
        self.router.add_api_route("/media/proxy", self.proxy_endpoint, methods=["GET"])

    def proxy_url(self, source_url: str) -> ProxyResult:
        base = build_public_base_url(self._config)
        quoted = quote(source_url, safe="")
        return ProxyResult(url=f"{base}/media/proxy?url={quoted}")

    async def proxy_endpoint(self, url: str) -> StreamingResponse:
        if not is_http_url(url):
            raise HTTPException(status_code=400, detail="仅支持 http/https URL")
        if not self._config.allow_loopback and _is_loopback(url):
            raise HTTPException(status_code=400, detail="禁止访问回环地址")

        async def stream() -> AsyncIterator[bytes]:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as resp:
                    if resp.status >= 400:
                        raise HTTPException(status_code=502, detail="上游拉取失败")
                    content_type = resp.headers.get("Content-Type", "")
                    if _is_m3u8(content_type, url):
                        text = await resp.text(errors="ignore")
                        rewritten = _rewrite_m3u8(text, url, self.proxy_url)
                        yield rewritten.encode("utf-8")
                        return
                    async for chunk in resp.content.iter_chunked(64 * 1024):
                        yield chunk

        return StreamingResponse(stream())


def _is_m3u8(content_type: str, url: str) -> bool:
    if "application/vnd.apple.mpegurl" in content_type:
        return True
    if urlparse(url).path.endswith(".m3u8"):
        return True
    return False


def _rewrite_m3u8(text: str, base_url: str, proxy_builder) -> str:
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            lines.append(line)
            continue
        absolute = urljoin(base_url, stripped)
        lines.append(proxy_builder(absolute).url)
    return "\n".join(lines)


def _is_loopback(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    return host in {"localhost", "127.0.0.1", "::1"}
