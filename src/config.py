# 投屏服务的共享配置与工具函数。

from __future__ import annotations

import os
import socket
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class AppConfig:
    host: str
    port: int
    public_host: str
    allow_loopback: bool
    playlist_path: str
    playlist_key: str


def load_config() -> AppConfig:
    host = os.getenv("WPLAYER_HOST", "0.0.0.0")
    port = int(os.getenv("WPLAYER_PORT", "8000"))
    public_host = os.getenv("WPLAYER_PUBLIC_HOST", "").strip()
    allow_loopback = os.getenv("WPLAYER_ALLOW_LOOPBACK", "false").lower() == "true"
    playlist_path = os.getenv("WPLAYER_PLAYLIST_PATH", "playlist.json")
    playlist_key = os.getenv("WPLAYER_PLAYLIST_KEY", "").strip()
    if not public_host:
        public_host = _guess_local_ip()
    return AppConfig(
        host=host,
        port=port,
        public_host=public_host,
        allow_loopback=allow_loopback,
        playlist_path=playlist_path,
        playlist_key=playlist_key,
    )


def _guess_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def build_public_base_url(config: AppConfig) -> str:
    return f"http://{config.public_host}:{config.port}"


def is_http_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"}
