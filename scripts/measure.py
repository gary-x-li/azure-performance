"""Health check polling and timing measurement."""

from __future__ import annotations

import time
from dataclasses import dataclass

import requests


@dataclass
class MeasurementResult:
    """Result of a single health check measurement."""
    duration_seconds: float
    status: str  # "success" or "timeout"
    http_status: int | None = None
    error: str | None = None


def poll_health(
    fqdn: str,
    timeout: int = 600,
    poll_interval: float = 2.0,
    start_time: float | None = None,
) -> MeasurementResult:
    """
    Poll the /healthz endpoint until a 200 response or timeout.

    Args:
        fqdn: The FQDN of the container app (without scheme).
        timeout: Maximum seconds to wait.
        poll_interval: Seconds between poll attempts.
        start_time: If provided, use this as the start time for measurement.
                    Otherwise, use the time this function is called.

    Returns:
        MeasurementResult with timing and status info.
    """
    if start_time is None:
        start_time = time.time()

    url = f"https://{fqdn}/healthz"
    last_error = None
    last_status = None

    while True:
        elapsed = time.time() - start_time
        if elapsed > timeout:
            return MeasurementResult(
                duration_seconds=round(elapsed, 2),
                status="timeout",
                http_status=last_status,
                error=str(last_error) if last_error else "timeout",
            )

        try:
            resp = requests.get(url, timeout=10)
            last_status = resp.status_code
            if resp.status_code == 200:
                return MeasurementResult(
                    duration_seconds=round(time.time() - start_time, 2),
                    status="success",
                    http_status=200,
                )
        except requests.RequestException as e:
            last_error = e

        time.sleep(poll_interval)
