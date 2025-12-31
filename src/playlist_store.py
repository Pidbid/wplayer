# 负责播放列表的读取、校验与写入。

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .config import is_http_url


class PlaylistError(ValueError):
    pass


def load_playlist(path: Path) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PlaylistError(f"播放列表JSON解析失败: {exc}") from exc
    _validate_playlist(data)
    return data


def save_playlist(path: Path, data: Any) -> None:
    _validate_playlist(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=4)
    with tempfile.NamedTemporaryFile("w", delete=False, dir=path.parent, encoding="utf-8") as tmp:
        tmp.write(payload)
        tmp.flush()
        os.fsync(tmp.fileno())
        temp_name = tmp.name
    os.replace(temp_name, path)


def _validate_playlist(data: Any) -> None:
    if not isinstance(data, list):
        raise PlaylistError("播放列表格式错误: 需要数组")
    for group in data:
        if not isinstance(group, dict):
            raise PlaylistError("播放列表格式错误: 每个分组必须是对象")
        group_name = group.get("name")
        items = group.get("playlist")
        if not isinstance(group_name, str) or not group_name.strip():
            raise PlaylistError("播放列表格式错误: 分组name不能为空")
        if not isinstance(items, list):
            raise PlaylistError("播放列表格式错误: playlist必须是数组")
        for item in items:
            if not isinstance(item, dict):
                raise PlaylistError("播放列表格式错误: 条目必须是对象")
            name = item.get("name")
            url = item.get("url")
            if not isinstance(name, str) or not name.strip():
                raise PlaylistError("播放列表格式错误: 条目name不能为空")
            if not isinstance(url, str) or not is_http_url(url):
                raise PlaylistError("播放列表格式错误: 条目url必须是http/https")
