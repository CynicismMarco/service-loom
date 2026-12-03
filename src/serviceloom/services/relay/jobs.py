"""Allowlisted job templates executed without a shell."""

import json
import logging
import re
import subprocess
import time
from pathlib import Path

from pydantic import BaseModel, Field

from serviceloom.core.errors import JobExecutionError, JobNotFoundError, JobParameterError
from serviceloom.core.models import JobResult

logger = logging.getLogger(__name__)

_JOB_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_PLACEHOLDER = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")
_PARAM_VALUE = re.compile(r"^[A-Za-z0-9_.:=@+-]{1,128}$")


class JobTemplate(BaseModel):
    description: str = ""
    command: list[str] = Field(min_length=1)
    timeout_seconds: int = Field(default=30, ge=1, le=300)


class JobRegistry:
    """A registry of trusted commands; callers may only choose a name."""

    def __init__(
        self,
        templates: dict[str, JobTemplate],
        root: Path,
        max_output_bytes: int = 64 * 1024,
    ) -> None:
        self._templates = templates
        self._root = root.resolve()
        self._max_output_bytes = max_output_bytes

    @classmethod
    def from_file(
        cls,
        path: Path,
        root: Path,
        max_output_bytes: int = 64 * 1024,
    ) -> "JobRegistry":
        if not path.is_file():
            return cls({}, root, max_output_bytes)

        data = json.loads(path.read_text(encoding="utf-8"))
        raw_jobs = data.get("jobs")
        if not isinstance(raw_jobs, dict):
            raise TypeError("jobs 配置缺少 jobs 对象")

        templates: dict[str, JobTemplate] = {}
        for name, value in raw_jobs.items():
            if not _JOB_NAME.fullmatch(name):
                raise ValueError(f"非法任务名: {name}")
            templates[name] = JobTemplate.model_validate(value)
        return cls(templates, root, max_output_bytes)

    def list_jobs(self) -> list[dict]:
        jobs = []
        for name, template in sorted(self._templates.items()):
            parameters = sorted(
                {
                    match.group(1)
                    for argument in template.command
                    for match in _PLACEHOLDER.finditer(argument)
                }
            )
            jobs.append(
                {
                    "name": name,
                    "description": template.description,
                    "parameters": parameters,
                    "timeout_seconds": template.timeout_seconds,
                }
            )
        return jobs

    def run(self, name: str, params: dict[str, str] | None = None) -> JobResult:
        template = self._templates.get(name)
        if template is None:
            raise JobNotFoundError(name)

        params = dict(params or {})
        used: set[str] = set()
        for argument in template.command:
            for match in _PLACEHOLDER.finditer(argument):
                key = match.group(1)
                if key not in params:
                    raise JobParameterError(f"缺少参数: {key}")
                value = str(params[key])
                if not _PARAM_VALUE.fullmatch(value):
                    raise JobParameterError(f"参数 {key} 含非法字符")
                used.add(key)

        extra = set(params) - used
        if extra:
            raise JobParameterError(f"存在未使用的参数: {', '.join(sorted(extra))}")

        rendered = [
            _PLACEHOLDER.sub(lambda match: str(params[match.group(1)]), argument)
            for argument in template.command
        ]

        started = time.perf_counter()
        try:
            completed = subprocess.run(
                rendered,
                cwd=self._root,
                shell=False,
                check=False,
                capture_output=True,
                text=True,
                timeout=template.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            raise JobExecutionError(f"任务 {name} 执行超时") from exc
        except OSError as exc:
            raise JobExecutionError(f"任务 {name} 无法启动: {exc}") from exc

        duration_ms = int((time.perf_counter() - started) * 1000)
        logger.info("job %s finished with code %s in %sms", name, completed.returncode, duration_ms)
        return JobResult(
            job=name,
            returncode=completed.returncode,
            stdout=self._truncate(completed.stdout),
            stderr=self._truncate(completed.stderr),
            duration_ms=duration_ms,
        )

    def _truncate(self, text: str) -> str:
        if len(text) <= self._max_output_bytes:
            return text
        return text[: self._max_output_bytes] + "\n[输出已截断]"
