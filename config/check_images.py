#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Builds the images of the server, the screen and the public site, and tries them.

Publishes nothing. Needs Docker, and nothing else:

    python3 config/check_images.py [--arch arm64]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_SAVED = "/home/appuser/.reformlab"
_PASSWORD = "only-for-this-check"


def _docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], cwd=_ROOT, check=True, text=True, stdout=subprocess.PIPE)
    return done.stdout.strip()


def _build(name: str, context: str, file: str, arch: str | None) -> str:
    image = f"reformlab-check-{name}"
    subprocess.run(["docker", "build", "-q", "-t", image, "-f", file, context], cwd=_ROOT, check=True)
    built = _docker("image", "inspect", "--format", "{{.Architecture}}", image)
    assert arch in (None, built), f"{name}: built for {built}, not {arch}"
    return image


@contextmanager
def _running(image: str, port: int, *options: str) -> Iterator[tuple[str, str]]:
    """Start a container, and give its name and its address."""
    name = f"{image}-{uuid.uuid4().hex[:8]}"
    try:
        _docker("run", "-d", "--name", name, "-p", f"127.0.0.1::{port}", *options, image)
        yield name, "http://" + _docker("port", name, str(port)).splitlines()[0]
    except BaseException:
        subprocess.run(["docker", "logs", "--tail", "60", name], check=False)
        raise
    finally:
        subprocess.run(["docker", "rm", "-f", name], check=False, stdout=subprocess.DEVNULL)


def _get(address: str, *, body: Any = None, files: dict[str, str] | None = None, token: str = "") -> bytes:
    """Return the answer of an address; wait up to a minute for a server that is starting."""
    data, kind = None if body is None else json.dumps(body).encode(), "application/json"
    if files:
        line = uuid.uuid4().hex
        part = f'--{line}\r\nContent-Disposition: form-data; name="files"; filename='
        parts = [f'{part}"{name}"\r\n\r\n{text}\r\n' for name, text in files.items()]
        data, kind = f"{''.join(parts)}--{line}--\r\n".encode(), f"multipart/form-data; boundary={line}"
    request = urllib.request.Request(address, data=data)
    request.add_header("Content-Type", kind)
    request.add_header("Authorization", f"Bearer {token}")
    for attempt in range(60):
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                content: bytes = answer.read()
                return content
        except urllib.error.HTTPError as exc:
            raise AssertionError(f"{address}: {exc.code} {exc.read()[:500]!r}") from exc
        except OSError:
            if attempt == 59:
                raise
            time.sleep(1)
    raise AssertionError("unreachable")


def _wait_until_healthy(name: str) -> None:
    """The deployment waits for this state before it sends visitors to a new container."""
    for _ in range(90):
        state = _docker("inspect", "--format", "{{.State.Health.Status}}", name)
        if state == "healthy":
            return
        assert state == "starting", f"{name} is {state}"
        time.sleep(1)
    raise AssertionError(f"{name} is not healthy after 90 seconds")


def check_server(arch: str | None) -> None:
    """The server starts, simulates, and finds its results again after a new deployment."""
    image = _build("server", ".", "Dockerfile", arch)
    volume = f"reformlab-check-{uuid.uuid4().hex[:8]}"
    options = ("-e", f"REFORMLAB_PASSWORD={_PASSWORD}", "-v", f"{volume}:{_SAVED}")

    def log_in(address: str) -> str:
        return str(json.loads(_get(f"{address}/api/auth/login", body={"password": _PASSWORD}))["token"])

    try:
        with _running(image, 8000, *options) as (name, address):
            token = log_in(address)
            tax = {
                "template_name": "carbon-tax-flat-no-redistribution",
                "policy": {"rate_schedule": {"2026": 44.6}},
                "population_id": "fr-deciles-2017",
                "start_year": 2026,
                "end_year": 2026,
            }
            run_id = json.loads(_get(f"{address}/api/runs", body=tax, token=token))["run_id"]
            # Same value as tests/acceptance/test_published_figures.py: EUR 5.51 bn a year
            answer = _get(f"{address}/api/indicators/effects", body={"run_id": run_id}, token=token)
            revenue = json.loads(answer)["data"]["revenue"][-1]
            assert abs(revenue / 5.51e9 - 1) < 0.002, f"revenue of {revenue}"
            check_made_population(address, token)
            assert _docker("exec", name, "whoami") == "appuser"
            assert run_id in _docker("exec", name, "ls", f"{_SAVED}/results")
            _wait_until_healthy(name)
        with _running(image, 8000, *options) as (_, address):
            saved = json.loads(_get(f"{address}/api/results/{run_id}", token=log_in(address)))
            assert saved["status"] == "completed"
    finally:
        subprocess.run(["docker", "volume", "rm", "-f", volume], check=False, stdout=subprocess.DEVNULL)


def check_made_population(address: str, token: str) -> None:
    """The server starts another process, with a limit of memory, and keeps the population that it makes."""
    example = json.loads(_get(f"{address}/api/populations/example", token=token))
    files = {"description.json": json.dumps(example["description"]), **example["tables"]}
    made = json.loads(_get(f"{address}/api/populations/build", files=files, token=token))
    assert made["rows"] == 10_000, made
    assert made["closeness"][0]["close"] == made["closeness"][0]["compared"], made["closeness"]


def check_screen(arch: str | None) -> None:
    """The page and its script are served, and a table goes through to the server."""
    image = _build("screen", ".", "frontend/Dockerfile", arch)
    # The image sends /api/ to the live server, and does not start without its address: give it another
    with _running(image, 8080, "--add-host", "api.reform-lab.eu:127.0.0.1") as (name, address):
        page = _get(f"{address}/").decode()
        script = page.split('src="', 1)[1].split('"', 1)[0]
        assert len(_get(address + script)) > 100_000, script
        # A table of 3 MB goes on to the server. None answers here: 502, and not 413 for "too large"
        try:
            urllib.request.urlopen(f"{address}/api/populations/upload", data=bytes(3_000_000), timeout=60)
        except urllib.error.HTTPError as exc:
            assert exc.code == 502, f"a table of 3 MB is refused: {exc.code}"
        else:
            raise AssertionError("something answers in place of the server")
        _wait_until_healthy(name)


def check_site(arch: str | None) -> None:
    with _running(_build("site", "website", "website/Dockerfile", arch), 8090) as (_, address):
        assert b"ReformLab" in _get(f"{address}/")
        assert _get(f"{address}/up") == b"ok"


def main() -> None:
    checks = {"server": check_server, "screen": check_screen, "site": check_site}
    parser = argparse.ArgumentParser(description="Build the three images and try them. Publishes nothing.")
    parser.add_argument("images", nargs="*", metavar="image", help=f"{', '.join(checks)}; all by default")
    parser.add_argument("--arch", help="fail when an image is built for another processor")
    options = parser.parse_args()
    for name in options.images or checks:
        start = time.monotonic()
        checks[name](options.arch)
        print(f"ok  {name} ({time.monotonic() - start:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
