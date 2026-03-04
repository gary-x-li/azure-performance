"""
ACA Startup Performance Benchmark

Runs the full test matrix: region × sku × infra_state × cache_state.
Measures wall-clock time from deployment to successful /healthz response.
"""

import argparse
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from deploy import (
    build_and_push_image,
    delete_resource_group,
    deploy_bicep,
    ensure_resource_group,
    scale_app,
    update_app_image,
    wait_for_zero_replicas,
)
from measure import poll_health
from report import print_summary, write_results

INFRA_DIR = Path(__file__).parent.parent / "infra"
CONTAINER_DIR = Path(__file__).parent.parent / "containers" / "health-probe"

# Test matrix dimensions
SKUS = ["consumption", "dedicated"]
INFRA_STATES = ["cold", "warm"]
CACHE_STATES = ["cached", "uncached"]

# Short labels for resource names to stay within 32-char Container App name limit
_SKU_SHORT = {"consumption": "con", "dedicated": "ded"}
_CACHE_SHORT = {"cached": "c", "uncached": "u"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ACA Startup Performance Benchmark")
    parser.add_argument(
        "--regions",
        nargs="+",
        default=["eastus", "westeurope"],
        help="Azure regions to test (default: eastus westeurope)",
    )
    parser.add_argument(
        "--prefix",
        default="acaperf",
        help="Resource name prefix (default: acaperf)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="Timeout in seconds for health check polling (default: 600)",
    )
    parser.add_argument(
        "--repetitions",
        type=int,
        default=1,
        help="Number of repetitions per test case (default: 1)",
    )
    parser.add_argument(
        "--skip-cleanup",
        action="store_true",
        help="Skip resource cleanup after benchmarking",
    )
    parser.add_argument(
        "--skus",
        nargs="+",
        default=SKUS,
        choices=SKUS,
        help="SKUs to test (default: consumption dedicated)",
    )
    parser.add_argument(
        "--infra-states",
        nargs="+",
        default=INFRA_STATES,
        choices=INFRA_STATES,
        help="Infrastructure states to test (default: cold warm)",
    )
    parser.add_argument(
        "--cache-states",
        nargs="+",
        default=CACHE_STATES,
        choices=CACHE_STATES,
        help="Cache states to test (default: cached uncached)",
    )
    return parser.parse_args()


def rg_name(prefix: str, region: str) -> str:
    return f"{prefix}-{region}-rg"


def run_cold_test(
    region: str,
    sku: str,
    cache_state: str,
    prefix: str,
    acr_name: str,
    acr_rg: str,
    acr_login_server: str,
    image_tag: str,
    timeout: int,
) -> dict:
    """Run a cold infrastructure test (full deploy from scratch)."""
    rg = rg_name(prefix, region)
    s = _SKU_SHORT[sku]
    env_name = f"{prefix}-{s}-env"
    app_name = f"{prefix}-{s}-{_CACHE_SHORT[cache_state]}-app"

    # Cold tests use a per-repetition resource group for isolation
    ensure_resource_group(rg, region)

    # For uncached tests, use a unique tag
    if cache_state == "uncached":
        tag = f"uncached-{int(time.time())}"
        build_and_push_image(acr_name, "health-probe", tag, str(CONTAINER_DIR), acr_rg)
        image = f"{acr_login_server}/health-probe:{tag}"
    else:
        image = f"{acr_login_server}/health-probe:{image_tag}"

    # Determine Bicep template and params
    is_dedicated = sku == "dedicated"
    params = {
        "envName": env_name,
        "appName": app_name,
        "location": region,
        "image": image,
        "useDedicatedEnvironment": str(is_dedicated).lower(),
    }

    start_time = time.time()
    outputs = deploy_bicep(
        resource_group=rg,
        template_file=str(INFRA_DIR / "main.bicep"),
        parameters=params,
        deployment_name=f"cold-{sku}-{cache_state}-{int(start_time)}",
    )

    fqdn = outputs.get("fqdn", {}).get("value", "")
    if not fqdn:
        return {
            "duration_seconds": round(time.time() - start_time, 2),
            "status": "error",
            "error": "No FQDN in deployment output",
        }

    result = poll_health(fqdn, timeout=timeout, start_time=start_time)
    return {
        "duration_seconds": result.duration_seconds,
        "status": result.status,
        "http_status": result.http_status,
        "error": result.error,
    }


def run_warm_test(
    region: str,
    sku: str,
    cache_state: str,
    prefix: str,
    acr_name: str,
    acr_rg: str,
    acr_login_server: str,
    image_tag: str,
    timeout: int,
) -> dict:
    """Run a warm infrastructure test (scale 0→1)."""
    rg = rg_name(prefix, region)
    s = _SKU_SHORT[sku]
    env_name = f"{prefix}-{s}-env"
    app_name = f"{prefix}-{s}-w-app"

    image = f"{acr_login_server}/health-probe:{image_tag}"

    # First, ensure the app exists with min=1 so the image is pulled
    is_dedicated = sku == "dedicated"
    params = {
        "envName": env_name,
        "appName": app_name,
        "location": region,
        "image": image,
        "useDedicatedEnvironment": str(is_dedicated).lower(),
        "minReplicas": "1",
    }

    print(f"\n  Setting up warm test: deploying {app_name}...", file=sys.stderr)
    outputs = deploy_bicep(
        resource_group=rg,
        template_file=str(INFRA_DIR / "main.bicep"),
        parameters=params,
        deployment_name=f"warm-setup-{sku}-{int(time.time())}",
    )

    fqdn = outputs.get("fqdn", {}).get("value", "")
    if not fqdn:
        return {
            "duration_seconds": 0,
            "status": "error",
            "error": "No FQDN in deployment output",
        }

    # Wait for it to be healthy first
    setup_result = poll_health(fqdn, timeout=timeout)
    if setup_result.status != "success":
        return {
            "duration_seconds": 0,
            "status": "error",
            "error": f"Setup phase failed: {setup_result.error}",
        }

    # Scale to 0
    print(f"  Scaling {app_name} to 0...", file=sys.stderr)
    scale_app(rg, app_name, min_replicas=0, max_replicas=1)
    wait_for_zero_replicas(rg, app_name)

    # For uncached, update to a new image tag
    if cache_state == "uncached":
        tag = f"uncached-{int(time.time())}"
        build_and_push_image(acr_name, "health-probe", tag, str(CONTAINER_DIR), acr_rg)
        update_app_image(rg, app_name, f"health-probe:{tag}", acr_login_server)
        time.sleep(5)  # Brief pause for the update to take effect

    # Now scale back to 1 and measure
    start_time = time.time()
    scale_app(rg, app_name, min_replicas=1, max_replicas=1)
    result = poll_health(fqdn, timeout=timeout, start_time=start_time)
    return {
        "duration_seconds": result.duration_seconds,
        "status": result.status,
        "http_status": result.http_status,
        "error": result.error,
    }


def main() -> None:
    args = parse_args()
    print("=" * 60)
    print("ACA Startup Performance Benchmark")
    print("=" * 60)
    print(f"Regions:      {args.regions}")
    print(f"SKUs:         {args.skus}")
    print(f"Infra states: {args.infra_states}")
    print(f"Cache states: {args.cache_states}")
    print(f"Repetitions:  {args.repetitions}")
    print(f"Timeout:      {args.timeout}s")
    print()

    results = []

    for region in args.regions:
        rg = rg_name(args.prefix, region)
        acr_name = re.sub(r'[^a-zA-Z0-9]', '', args.prefix) + region.replace(' ', '') + 'acr'
        acr_login_server = f"{acr_name}.azurecr.io"

        # Provision shared infra: resource group + ACR
        print(f"\n[{region}] Setting up shared infrastructure...")
        ensure_resource_group(rg, region)
        deploy_bicep(
            resource_group=rg,
            template_file=str(INFRA_DIR / "modules" / "acr.bicep"),
            parameters={"name": acr_name, "location": region},
            deployment_name=f"acr-{region}",
        )

        # Build and push the base image
        print(f"[{region}] Building and pushing health-probe image...")
        image_tag = "latest"
        build_and_push_image(acr_name, "health-probe", image_tag, str(CONTAINER_DIR), rg)

        # Run test matrix for this region
        for sku in args.skus:
            for infra_state in args.infra_states:
                for cache_state in args.cache_states:
                    for rep in range(1, args.repetitions + 1):
                        label = f"{region}/{sku}/{infra_state}/{cache_state}"
                        if args.repetitions > 1:
                            label += f" (rep {rep})"
                        print(f"\n{'─' * 50}")
                        print(f"Running: {label}")
                        print(f"{'─' * 50}")

                        try:
                            if infra_state == "cold":
                                s = _SKU_SHORT[sku]
                                c = _CACHE_SHORT[cache_state]
                                cold_prefix = f"{args.prefix}-{s}{c}r{rep}"
                                test_result = run_cold_test(
                                    region=region,
                                    sku=sku,
                                    cache_state=cache_state,
                                    prefix=cold_prefix,
                                    acr_name=acr_name,
                                    acr_rg=rg,
                                    acr_login_server=acr_login_server,
                                    image_tag=image_tag,
                                    timeout=args.timeout,
                                )
                            else:
                                test_result = run_warm_test(
                                    region=region,
                                    sku=sku,
                                    cache_state=cache_state,
                                    prefix=args.prefix,
                                    acr_name=acr_name,
                                    acr_rg=rg,
                                    acr_login_server=acr_login_server,
                                    image_tag=image_tag,
                                    timeout=args.timeout,
                                )
                        except Exception as e:
                            test_result = {
                                "duration_seconds": 0,
                                "status": "error",
                                "http_status": None,
                                "error": str(e),
                            }

                        row = {
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "region": region,
                            "sku": sku,
                            "infra_state": infra_state,
                            "cache_state": cache_state,
                            "repetition": rep,
                            **test_result,
                        }
                        results.append(row)
                        status = test_result["status"]
                        dur = test_result["duration_seconds"]
                        print(f"  Result: {status} in {dur}s")

    # Report
    print_summary(results)
    write_results(results)

    # Cleanup
    if not args.skip_cleanup:
        print("\nCleaning up resource groups...")
        for region in args.regions:
            rg = rg_name(args.prefix, region)
            print(f"  Deleting {rg}...")
            try:
                delete_resource_group(rg)
            except Exception as e:
                print(f"  Warning: cleanup failed for {rg}: {e}", file=sys.stderr)
            # Also clean up per-test cold resource groups
            for s_key, s_val in _SKU_SHORT.items():
                for c_key, c_val in _CACHE_SHORT.items():
                    for rep in range(1, args.repetitions + 1):
                        cold_rg = rg_name(f"{args.prefix}-{s_val}{c_val}r{rep}", region)
                        try:
                            delete_resource_group(cold_rg)
                        except Exception:
                            pass
    else:
        print("\nSkipping cleanup (--skip-cleanup specified).")

    print("\nDone!")


if __name__ == "__main__":
    main()
