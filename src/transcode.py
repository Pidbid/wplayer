# 负责转码任务管理与HLS输出。

from __future__ import annotations

import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict
from urllib.parse import quote

from .config import AppConfig, build_public_base_url


@dataclass
class TranscodeJob:
    job_id: str
    source: str
    output_dir: Path
    process: subprocess.Popen


class TranscodeManager:
    def __init__(self, config: AppConfig, work_dir: Path | None = None) -> None:
        self._config = config
        self._work_dir = work_dir or Path(".wplayer")
        self._work_dir.mkdir(parents=True, exist_ok=True)
        self._jobs: Dict[str, TranscodeJob] = {}

    def start(self, source_url: str) -> str:
        job_id = uuid.uuid4().hex[:12]
        output_dir = self._work_dir / job_id
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "index.m3u8"

        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            source_url,
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-f",
            "hls",
            "-hls_time",
            "6",
            "-hls_list_size",
            "6",
            "-hls_flags",
            "delete_segments",
            str(output_path),
        ]

        process = subprocess.Popen(cmd)
        job = TranscodeJob(job_id=job_id, source=source_url, output_dir=output_dir, process=process)
        self._jobs[job_id] = job

        base = build_public_base_url(self._config)
        return f"{base}/media/hls/{quote(job_id)}/index.m3u8"

    def stop(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        if job.process.poll() is None:
            job.process.terminate()
        shutil.rmtree(job.output_dir, ignore_errors=True)
        self._jobs.pop(job_id, None)

    def hls_root(self) -> Path:
        return self._work_dir

    def active_jobs(self) -> Dict[str, TranscodeJob]:
        return dict(self._jobs)
