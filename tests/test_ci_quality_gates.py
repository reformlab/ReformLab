# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The checks that GitHub runs before a merge, and what may start a deployment."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import yaml

from reformlab.server.routes.populations import MAX_UPLOAD_SIZE

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CI_WORKFLOW_PATH = PROJECT_ROOT / ".github" / "workflows" / "ci.yml"
DEPLOY_WORKFLOW_PATH = PROJECT_ROOT / ".github" / "workflows" / "deploy.yml"
DOCS_WORKFLOW_PATH = PROJECT_ROOT / ".github" / "workflows" / "docs.yml"
PYPROJECT_PATH = PROJECT_ROOT / "pyproject.toml"


def _load_ci_workflow() -> dict[str, object]:
    content = CI_WORKFLOW_PATH.read_text(encoding="utf-8")
    data = yaml.safe_load(content)
    if isinstance(data, dict):
        return data
    return {}


def _check_job_run_commands(job: str = "check") -> list[str]:
    workflow = _load_ci_workflow()
    jobs = workflow.get("jobs")
    if not isinstance(jobs, dict):
        return []
    check_job = jobs.get(job)
    if not isinstance(check_job, dict):
        return []
    steps = check_job.get("steps")
    if not isinstance(steps, list):
        return []

    commands: list[str] = []
    for step in steps:
        if isinstance(step, dict):
            run = step.get("run")
            if isinstance(run, str):
                commands.append(run)
    return commands


def _load_pyproject() -> dict[str, object]:
    content = PYPROJECT_PATH.read_text(encoding="utf-8")
    data = tomllib.loads(content)
    if isinstance(data, dict):
        return data
    return {}


def test_ci_workflow_has_required_quality_gate_commands() -> None:
    """CI check job enforces lint, types and tests with coverage."""
    commands = _check_job_run_commands()

    assert "uv run ruff check src tests" in commands
    assert "uv run mypy src" in commands
    assert "uv run pytest -n auto --cov=src/reformlab --cov-report=term-missing tests/" in commands


def test_ci_workflow_checks_the_frontend() -> None:
    commands = _check_job_run_commands("frontend")
    for command in ("npm ci", "npm run typecheck", "npm run lint", "npm test", "npm run build"):
        assert command in commands


def test_ci_workflow_tries_the_images_for_the_processor_of_the_server() -> None:
    assert "python3 config/check_images.py --arch arm64" in _check_job_run_commands("images")
    kamal = (PROJECT_ROOT / "config" / "deploy.yml").read_text(encoding="utf-8")
    assert "\n  arch: arm64\n" in kamal


def test_merging_puts_nothing_online() -> None:
    """Only a person who starts the workflow by hand publishes the app, the site or the documentation."""
    # YAML reads the key "on" as True.
    deploy = yaml.safe_load(DEPLOY_WORKFLOW_PATH.read_text(encoding="utf-8"))
    assert set(deploy[True]) == {"workflow_dispatch"}

    docs = yaml.safe_load(DOCS_WORKFLOW_PATH.read_text(encoding="utf-8"))
    assert set(docs[True]) == {"workflow_dispatch", "pull_request"}
    assert docs["jobs"]["deploy"]["if"] == "github.event_name == 'workflow_dispatch'"


def test_what_starts_by_itself_has_no_means_to_publish() -> None:
    """Any workflow, present or future: without a secret or a right to write, nothing goes online."""
    workflows = sorted(DEPLOY_WORKFLOW_PATH.parent.iterdir())
    assert {CI_WORKFLOW_PATH, DOCS_WORKFLOW_PATH} <= set(workflows)
    for path in workflows:
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        if set(workflow[True]) == {"workflow_dispatch"}:
            continue
        assert workflow["permissions"] == {"contents": "read"}, path.name
        for name, job in workflow["jobs"].items():
            if job.get("if") == "github.event_name == 'workflow_dispatch'":
                continue
            text = yaml.dump(job)
            assert "permissions" not in job, f"{path.name}: {name}"
            assert "secrets" not in text and "github.token" not in text, f"{path.name}: {name}"


def test_what_each_push_leaves_out_runs_each_night() -> None:
    """Only the downloads are left to ``check.sh full``: they depend on the sites of others."""
    left_out = set(re.findall(r"not (\w+)", _load_pyproject()["tool"]["pytest"]["ini_options"]["addopts"]))
    workflow = yaml.safe_load((CI_WORKFLOW_PATH.parent / "slow-tests.yml").read_text(encoding="utf-8"))
    triggers = workflow[True]  # YAML reads the word "on" as true
    asked = " ".join(workflow["jobs"]["slow"]["strategy"]["matrix"]["tests"])

    assert left_out == {"integration", "scale", "nightly", "network"}
    assert all(name in asked for name in left_out - {"network"})
    assert "schedule" in triggers
    # An out-of-date answer recorded for the screen breaks a test with the real OpenFisca, and no other
    assert {"src/**", "frontend/src/__tests__/fixtures/**"} <= set(triggers["pull_request"]["paths"])


def test_the_weekly_control_of_the_sources_fails_when_the_script_does() -> None:
    path = DEPLOY_WORKFLOW_PATH.with_name("sources.yml")
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(workflow[True]) == {"schedule", "workflow_dispatch"}
    *_, control = workflow["jobs"]["sources"]["steps"]
    assert "examples/populations/check_sources.py" in control["run"]
    # "bash" alone adds pipefail: without it, tee would hide the failure
    assert control["shell"] == "bash"


def test_nothing_is_deployed_before_the_checks_pass() -> None:
    jobs = yaml.safe_load(DEPLOY_WORKFLOW_PATH.read_text(encoding="utf-8"))["jobs"]
    assert jobs["checks"] == {"uses": "./.github/workflows/ci.yml"}

    def waits_for_checks(name: str) -> bool:
        needs = jobs[name].get("needs", [])
        parents = [needs] if isinstance(needs, str) else needs
        return "checks" in parents or any(waits_for_checks(parent) for parent in parents)

    assert all(waits_for_checks(name) for name in jobs if name != "checks")


def test_the_way_to_the_server_lets_through_what_the_server_accepts() -> None:
    """A table of 100 MB, and a run of several minutes: by default 1 MB, 60 seconds and 30 seconds."""
    nginx = (PROJECT_ROOT / "frontend/nginx.conf").read_text(encoding="utf-8")
    (megabytes,) = re.findall(r"client_max_body_size (\d+)m;", nginx)
    assert int(megabytes) * 1024**2 > MAX_UPLOAD_SIZE
    (seconds,) = re.findall(r"proxy_read_timeout (\d+)s;", nginx)
    kamal = (PROJECT_ROOT / "config/deploy.yml").read_text(encoding="utf-8")
    assert re.findall(r"response_timeout: (\d+)", kamal) == [seconds, seconds]  # the server, and the screen


def test_pyproject_coverage_threshold_is_configured() -> None:
    """Coverage config enforces Phase 1 fail-under threshold with source scoping."""
    pyproject = _load_pyproject()
    tool = pyproject.get("tool")
    assert isinstance(tool, dict)

    coverage = tool.get("coverage")
    assert isinstance(coverage, dict)

    run_config = coverage.get("run")
    assert isinstance(run_config, dict)
    assert run_config.get("source") == ["src/reformlab"]
    assert run_config.get("branch") is True

    report_config = coverage.get("report")
    assert isinstance(report_config, dict)
    assert report_config.get("fail_under") == 80
    assert report_config.get("show_missing") is True


def test_pyproject_dev_dependencies_include_pytest_cov() -> None:
    """pytest-cov is available in dev dependencies for local/CI parity."""
    pyproject = _load_pyproject()
    project = pyproject.get("project")
    assert isinstance(project, dict)

    optional_dependencies = project.get("optional-dependencies")
    assert isinstance(optional_dependencies, dict)
    dev_dependencies = optional_dependencies.get("dev")
    assert isinstance(dev_dependencies, list)

    assert any(
        isinstance(dependency, str) and dependency.startswith("pytest-cov")
        for dependency in dev_dependencies
    )
