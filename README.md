# Azure Performance Benchmarks

Measures Azure resource startup performance — currently focused on Azure Container Apps (ACA).

## Prerequisites

- [Azure CLI](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli) (logged in via `az login`)
- [Docker](https://docs.docker.com/get-docker/) (for local testing; ACR Tasks handles remote builds)
- Python 3.10+
- An Azure subscription with permissions to create resource groups, ACR, and Container Apps

## Quick Start

```powershell
# Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate

# Install Python dependencies
pip install -r scripts/requirements.txt

# Run the full benchmark (default: eastus + westeurope, all test combinations)
python scripts/benchmark.py

# Run with specific options
python scripts/benchmark.py `
  --regions eastus `
  --skus consumption `
  --repetitions 3

# Keep resources after run (useful for debugging)
python scripts/benchmark.py --skip-cleanup
```

## What It Measures

Wall-clock time from deployment initiation to a successful HTTP 200 on `/healthz`.

### Test Matrix

| Dimension | Values | What It Tests |
|---|---|---|
| **Region** | `eastus`, `westeurope` | Cross-continent latency differences |
| **SKU** | `consumption`, `dedicated` | Serverless vs dedicated workload profile (D4) |
| **Infra State** | `cold`, `warm` | Full deploy vs scale 0→1 |
| **Cache State** | `cached`, `uncached` | Pre-pulled image vs fresh image tag |

### Test Settings Explained

#### Consumption vs Dedicated

- **Consumption** — deploys the Container App into a serverless [Consumption-plan](https://learn.microsoft.com/en-us/azure/container-apps/plans#consumption) ACA Environment. Azure allocates compute on-demand; there is no reserved capacity.
- **Dedicated** — deploys into a [Dedicated workload-profile](https://learn.microsoft.com/en-us/azure/container-apps/plans#dedicated) ACA Environment (D4). A node is provisioned for the profile, so startup includes any node-allocation overhead.

#### Cold vs Warm

- **Cold** — measures a full deployment from scratch. A fresh resource group is created beforehand (not included in the measurement), then the timer starts when the Bicep deployment begins. The deployment provisions both the ACA Environment and the Container App. The clock stops when the app's `/healthz` endpoint returns HTTP 200. This captures environment creation, image pull, container startup, and networking readiness.
- **Warm** — measures a scale-from-zero restart. The ACA Environment and Container App are deployed ahead of time and verified healthy, then the app is scaled to 0 replicas. Once zero replicas are confirmed, the timer starts when the scale-to-1 command is issued and stops when `/healthz` returns HTTP 200. This isolates container scheduling and startup time without environment provisioning overhead.

#### Cached vs Uncached

- **Cached** — uses the `health-probe:latest` image that was already pushed to ACR earlier in the run. Because the image tag is unchanged, the ACA node may have the image layers cached from a prior pull, so startup only reflects container scheduling and process initialization.
- **Uncached** — pushes the same image with a unique timestamp-based tag (e.g., `health-probe:uncached-1709567890`) so ACA sees a tag it has never pulled before and must perform a full image pull. Note that ACR itself still has the layer blobs cached — registries store layers by content digest, so identical layers aren't duplicated. The unique tag only busts the cache on the ACA node, forcing it to re-download and extract layers from ACR. This captures the image-pull and extraction overhead on the node, not a fundamentally different image build.

## CLI Options

| Flag | Default | Description |
|---|---|---|
| `--regions` | `eastus westeurope` | Regions to benchmark |
| `--skus` | `consumption dedicated` | ACA SKUs to test |
| `--infra-states` | `cold warm` | Infrastructure states |
| `--cache-states` | `cached uncached` | Image cache states |
| `--prefix` | `acaperf` | Resource naming prefix |
| `--timeout` | `600` | Health check timeout (seconds) |
| `--repetitions` | `1` | Runs per test case |
| `--skip-cleanup` | off | Keep resources after run |

## Results

CSV files are written to `results/` with columns: `timestamp, region, sku, infra_state, cache_state, duration_seconds, status, http_status, error, repetition`.

## Known Errors

| Error | Cause | Notes |
|---|---|---|
| `AKSCapacityHeavyUsage` | The target region has no free-tier AKS capacity available. ACA Environments are backed by AKS clusters, and Azure may reject cluster creation when a region is under heavy load. | This is transient — retry later or use a different region. A subsequent `ManagedEnvironmentInCreateFailedState` error is often a cascading result of this same issue: the ACA Environment enters a `CreateFailed` state because its underlying AKS cluster was never provisioned. |

> **Note:** Organization-level Azure policies may also deny resource creation in certain regions. If all deployments to a region fail consistently (not just during capacity shortages), check whether your subscription has Azure Policy assignments restricting allowed locations.

## Project Structure

```
containers/health-probe/   Minimal Go HTTP server (~7MB image)
infra/modules/              Reusable Bicep modules (ACR, ACA env, ACA app)
infra/main.bicep            Orchestrates modules for a single deployment
scripts/                    Python benchmark orchestration
results/                    CSV output (git-ignored)
```
