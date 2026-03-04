"""Deployment helpers wrapping Azure CLI commands."""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from typing import Optional

_IS_WINDOWS = platform.system() == "Windows"


def run_az(args: list[str], capture: bool = True) -> dict | str:
    """Run an az CLI command and return parsed JSON or raw output."""
    cmd = ["az"] + args
    if capture:
        cmd += ["-o", "json"]
    print(f"  → az {' '.join(args[:4])}...", file=sys.stderr)
    result = subprocess.run(cmd, capture_output=capture, text=True, shell=_IS_WINDOWS)
    if result.returncode != 0:
        stderr = result.stderr if capture else ""
        raise RuntimeError(f"az command failed (exit {result.returncode}): {stderr}")
    if capture and result.stdout.strip():
        return json.loads(result.stdout)
    return result.stdout if capture else ""


def ensure_resource_group(name: str, location: str) -> None:
    """Create resource group if it doesn't exist."""
    run_az(["group", "create", "--name", name, "--location", location])


def deploy_bicep(
    resource_group: str,
    template_file: str,
    parameters: Optional[dict] = None,
    deployment_name: Optional[str] = None,
) -> dict:
    """Deploy a Bicep template and return the deployment outputs."""
    args = [
        "deployment", "group", "create",
        "--resource-group", resource_group,
        "--template-file", template_file,
    ]
    if deployment_name:
        args += ["--name", deployment_name]
    if parameters:
        param_pairs = [f"{k}={v}" for k, v in parameters.items()]
        args += ["--parameters"] + param_pairs
    result = run_az(args)
    return result.get("properties", {}).get("outputs", {})


def build_and_push_image(
    acr_name: str,
    image_name: str,
    tag: str,
    dockerfile_dir: str,
    resource_group: str | None = None,
) -> str:
    """Build and push a container image using ACR tasks."""
    full_image = f"{image_name}:{tag}"
    args = [
        "acr", "build",
        "--registry", acr_name,
        "--image", full_image,
    ]
    if resource_group:
        args += ["--resource-group", resource_group]
    args.append(dockerfile_dir)
    run_az(args, capture=False)
    return full_image


def update_app_image(
    resource_group: str,
    app_name: str,
    image: str,
    acr_login_server: str,
) -> None:
    """Update a Container App's image to trigger a new deployment."""
    run_az([
        "containerapp", "update",
        "--resource-group", resource_group,
        "--name", app_name,
        "--image", f"{acr_login_server}/{image}",
    ], capture=False)


def scale_app(
    resource_group: str,
    app_name: str,
    min_replicas: int,
    max_replicas: int,
) -> None:
    """Scale a Container App's replica count."""
    run_az([
        "containerapp", "update",
        "--resource-group", resource_group,
        "--name", app_name,
        "--min-replicas", str(min_replicas),
        "--max-replicas", str(max_replicas),
    ], capture=False)


def wait_for_zero_replicas(
    resource_group: str,
    app_name: str,
    timeout: int = 300,
    poll_interval: int = 10,
) -> None:
    """Wait until the app has 0 running replicas."""
    start = time.time()
    while time.time() - start < timeout:
        result = run_az([
            "containerapp", "replica", "list",
            "--resource-group", resource_group,
            "--name", app_name,
        ])
        if isinstance(result, list) and len(result) == 0:
            print("  → App scaled to 0 replicas", file=sys.stderr)
            return
        time.sleep(poll_interval)
    raise TimeoutError(f"App {app_name} did not scale to 0 within {timeout}s")


def delete_resource_group(name: str) -> None:
    """Delete a resource group (no confirmation)."""
    run_az(["group", "delete", "--name", name, "--yes", "--no-wait"], capture=False)
