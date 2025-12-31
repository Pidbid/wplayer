# 播放列表存储校验测试。

import json

import pytest

from src.playlist_store import PlaylistError, load_playlist, save_playlist


def test_save_and_load_playlist(tmp_path) -> None:
    path = tmp_path / "playlist.json"
    data = [{"name": "示例", "playlist": [{"name": "第一集", "url": "https://example.com/a.m3u8"}]}]
    save_playlist(path, data)
    loaded = load_playlist(path)
    assert loaded == data


def test_invalid_playlist_rejected(tmp_path) -> None:
    path = tmp_path / "playlist.json"
    bad = [{"name": "示例", "playlist": [{"name": "缺少URL"}]}]
    with pytest.raises(PlaylistError):
        save_playlist(path, bad)


def test_invalid_json_file(tmp_path) -> None:
    path = tmp_path / "playlist.json"
    path.write_text("{bad json", encoding="utf-8")
    with pytest.raises(PlaylistError):
        load_playlist(path)
