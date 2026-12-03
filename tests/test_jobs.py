import json
import sys

import pytest

from serviceloom.core.errors import JobNotFoundError, JobParameterError
from serviceloom.services.relay.jobs import JobRegistry


def write_jobs(tmp_path, command, name="echo"):
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text(
        json.dumps(
            {
                "jobs": {
                    name: {
                        "description": "test job",
                        "command": command,
                        "timeout_seconds": 10,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    return JobRegistry.from_file(jobs_file, tmp_path)


def test_run_allowlisted_job_with_parameter(tmp_path):
    registry = write_jobs(
        tmp_path,
        [sys.executable, "-c", "import sys; print(sys.argv[1])", "{message}"],
    )

    result = registry.run("echo", {"message": "hello.world"})

    assert result.returncode == 0
    assert result.stdout.strip() == "hello.world"
    assert result.stderr == ""


def test_reject_shell_metacharacters(tmp_path):
    registry = write_jobs(
        tmp_path,
        [sys.executable, "-c", "import sys; print(sys.argv[1])", "{message}"],
    )

    with pytest.raises(JobParameterError):
        registry.run("echo", {"message": "hello; rm -rf /"})


def test_reject_missing_and_extra_parameters(tmp_path):
    registry = write_jobs(
        tmp_path,
        [sys.executable, "-c", "import sys; print(sys.argv[1])", "{message}"],
    )

    with pytest.raises(JobParameterError):
        registry.run("echo", {})
    with pytest.raises(JobParameterError):
        registry.run("echo", {"message": "ok", "other": "value"})


def test_unknown_job_is_rejected(tmp_path):
    registry = write_jobs(tmp_path, [sys.executable, "--version"])

    with pytest.raises(JobNotFoundError):
        registry.run("unknown", {})


def test_missing_jobs_file_yields_empty_registry(tmp_path):
    registry = JobRegistry.from_file(tmp_path / "missing.json", tmp_path)
    assert registry.list_jobs() == []


def test_list_jobs_exposes_parameter_names(tmp_path):
    registry = write_jobs(
        tmp_path,
        [sys.executable, "-c", "import sys; print(sys.argv[1])", "{message}"],
    )

    jobs = registry.list_jobs()
    assert jobs[0]["name"] == "echo"
    assert jobs[0]["parameters"] == ["message"]
