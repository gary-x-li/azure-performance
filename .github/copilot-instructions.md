# Copilot Instructions for azure-performance

## Project Purpose

This repo benchmarks Azure resource startup performance. Currently measures Azure Container Apps (ACA) cold-start and scale-up times across regions, SKUs, infrastructure states, and image caching scenarios.

## Architecture

- **`containers/health-probe/`** — Minimal Go HTTP server with `/healthz` endpoint. Built as a distroless container (~7MB) to minimize image-pull noise in measurements.
- **`infra/modules/`** — Reusable Bicep modules: ACR, ACA Environment (consumption + dedicated workload profiles), Container App. Composed by `infra/main.bicep`.
- **`scripts/`** — Python orchestration layer:
  - `benchmark.py` — Entry point. Runs the full test matrix and coordinates everything.
  - `deploy.py` — Azure CLI wrappers (resource groups, Bicep deployments, ACR builds, scaling).
  - `measure.py` — Polls `/healthz` and records wall-clock timing.
  - `report.py` — Writes CSV results and prints console summary.

## Key Conventions

- **Measurement metric**: wall-clock seconds from deployment/scale command to HTTP 200 on `/healthz`.
- **Cold test**: full Bicep deployment of environment + app from scratch. Uses per-repetition resource groups to ensure isolation.
- **Warm test**: deploy app first, scale to 0, wait for zero replicas, then scale to 1 and time it.
- **Cache busting**: "uncached" tests push the same image with a unique timestamp-based tag so ACA/ACR treats it as new.
- **Bicep parameterization**: `main.bicep` uses a `useDedicatedEnvironment` bool to switch between consumption and dedicated workload profile environments via conditional modules.
- All `az` CLI calls go through `deploy.run_az()` which handles JSON parsing and error reporting.

## Running

```bash
pip install -r scripts/requirements.txt
python scripts/benchmark.py                    # Full matrix
python scripts/benchmark.py --regions eastus   # Single region
python scripts/benchmark.py --skip-cleanup     # Keep resources
```

## Adding New Azure Resources

When adding benchmarks for new resource types beyond ACA:
1. Add Bicep modules under `infra/modules/`
2. Add a new main Bicep file or extend `infra/main.bicep` with conditional logic
3. Add deployment/measurement functions following the pattern in `deploy.py` and `measure.py`
4. Extend the test matrix in `benchmark.py` with new CLI args
