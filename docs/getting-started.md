# Getting Started

This guide takes a fresh clone from installation to a small, local AccessGraph run. It uses the Checkout SPA and the fake judgment provider so the workflow is reproducible without credentials or network-backed model calls.

## Prerequisites

- Git for Windows, including `git` on `PATH`.
- Python 3.12 is recommended. The current development environment uses Python 3.12.3.
- Node.js must satisfy the Vite lockfiles: `^20.19.0 || >=22.12.0`. The current development environment uses Node 24.15.0 and npm 11.12.1.
- A Chromium-compatible browser installed through Playwright.

Clone the repository from Windows PowerShell:

```powershell
git clone https://github.com/NadeenAhmad/accessgraph.git
cd accessgraph
```

Repository access depends on the GitHub repository visibility and your account permissions. Unless a section says otherwise, run all subsequent commands from this repository root.

Create and activate the Python environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
```

Install each maintained SPA from its lockfile:

```powershell
npm.cmd ci --prefix benchmarks/local-spas/checkout-flow
npm.cmd ci --prefix benchmarks/local-spas/booking-scheduler
```

The repository does not currently contain a runnable Task Manager SPA. Task Manager appears in the submitted-thesis history, but there is no local package or startup command to reproduce it from this checkout.

## Start A Local SPA

Run Checkout on port 4173:

```powershell
npm.cmd run dev --prefix benchmarks/local-spas/checkout-flow -- --host 127.0.0.1 --port 4173
```

Booking Scheduler can run separately on port 4174:

```powershell
npm.cmd run dev --prefix benchmarks/local-spas/booking-scheduler -- --host 127.0.0.1 --port 4174
```

Keep the chosen SPA process running while crawling it. Both commands bind to localhost only.

## Create A Local Crawl Configuration

Copying the checked-in external-site example is not recommended for a first run. Create an ignored local file under `runs/` instead:

```powershell
$config = @'
{
  "url": "http://127.0.0.1:4173/",
  "headless": true,
  "runs_dir": "runs/local-checkout",
  "crawl": {
    "max_states": 8,
    "max_depth": 4,
    "max_actions_per_state": 5,
    "scope_policy": "same_origin"
  }
}
'@
[System.IO.Directory]::CreateDirectory((Join-Path $PWD "runs")) | Out-Null
[System.IO.File]::WriteAllText(
  (Join-Path $PWD "runs\crawler_config.local.json"),
  $config,
  [System.Text.UTF8Encoding]::new($false)
)
```

Check the active CLI contract at any time with:

```powershell
python accessgraph.py --help
python accessgraph.py crawl --help
python accessgraph.py candidates --help
python accessgraph.py judge --help
python accessgraph.py report --help
```

## Run The Pipeline

### 1. Crawl

```powershell
python accessgraph.py crawl --config runs/crawler_config.local.json
$run = (Get-ChildItem runs\local-checkout -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
```

The crawl creates a timestamped directory under `runs/local-checkout`; the second command stores the newest directory in `$run`. It contains captured states, screenshots, DOM and accessibility evidence, transitions, and the graph manifest. The exact files depend on the states discovered within the configured bounds.

### 2. Build candidates

```powershell
python accessgraph.py candidates --run $run
```

Candidates are saved under the run directory, including `candidates/candidates.jsonl`. They are evidence-backed hypotheses, not confirmed violations.

### 3. Exercise judgment without a model

```powershell
python accessgraph.py judge --run $run --provider fake --judgment-run-id local-fake
```

The fake provider tests prompt construction, serialization, saved-judgment handling, and reporting. It does not provide a meaningful accessibility assessment.

### 4. Build a report

```powershell
python accessgraph.py report --run $run --judgment-run-id local-fake
```

Judgments are stored under `$run/confirmations/local-fake/`; reporting artifacts are written under `$run/reports/`. Open the generated `report.html` in a browser or read `report.md`. Keep generated run directories out of version control.

## Real Model Providers

Real model use is optional and separate from crawling and candidate generation. It requires explicit provider and model selection.

For OpenAI, provide credentials through the environment and choose a model:

```powershell
$env:OPENAI_API_KEY = "..."
python accessgraph.py judge --run $run --provider openai --model <model-name> --limit 10 --judgment-run-id local-openai
```

For a local Ollama service:

```powershell
$env:ACCESSGRAPH_OLLAMA_BASE_URL = "http://127.0.0.1:11434/api"
python accessgraph.py judge --run $run --provider ollama --model <local-model> --limit 10 --judgment-run-id local-ollama
```

`OLLAMA_BASE_URL` is also recognized. Vision-capable provider names are `openai-vision` and `ollama-vision`. Provider availability, credentials, model access, cost, and saved artifacts must be recorded with any reported model result. Never treat deterministic seeded recovery as an LLM detection result.

## Inspect Controlled Benchmarks

Validate a representative Checkout case without contacting a model:

```powershell
python scripts/benchmarks/checkout/validate_batch.py --profile checkout-co-sem-052
```

Open the researcher-accepted dataset in Benchmark Explorer:

```powershell
python scripts/benchmarks/serve_benchmark_explorer.py --port 8765
```

The server prints its loopback URL and opens the default browser. Choose a coverage
cell to open its matching cases, or use **Cases** to search and filter directly.
Select a case to compare saved clean and seeded screenshots, then expand the DOM,
AX, or semantic-context evidence as needed. Interaction cases show the recorded
source, action, and destination for each variant, with destination screenshots
where captured. Independent references remain in the dataset and are not shown
in the case view. The affected-element outline
is available only when the capture records enough information to align the
element's bounds with the image; otherwise the locator remains visible.
Multimedia cases provide
captions, narration, and the original video when it is available and verified.

The Explorer loads the canonical `accessgraph-dataset/` next to the repository
scripts; no per-case registration is needed. A later release on the same schema
is discoverable after checkout and restart with its updated cases, annotations,
taxonomy, manifest, and statistics. Saved inspection needs only Python (3.11+)
and a browser, not Node, Playwright, the crawler, credentials, or the separate
verification bundle.

### Optional: Windows-managed live exploration

Use the Node.js version required by the fixture lockfiles. From the repository
root, install the locked dependencies for the apps you want to explore:

```powershell
python -m pip install playwright
python -m playwright install chromium
npm ci --prefix benchmarks/explorer-fixtures/checkout-flow
npm ci --prefix benchmarks/explorer-fixtures/booking-scheduler
npm ci --prefix extension/apps/course-portal
npm ci --prefix extension/apps/finance-portal
npm ci --prefix extension/apps/task-manager
```

Start the Explorer with the command above. Select a case, choose **Clean** or
**Seeded**, then select **Launch SPA** above the recorded comparison. The launcher
opens a separate Chromium window with the selected profile. Use that window,
including its DevTools accessibility inspector, rather than copying the URL into
a new browser that does not have the profile. Follow the recorded state and
interaction information in the case. Checkout starts at Products; the other
runners navigate to their configured workflow state. Additional interaction
may be needed, such as activating **Change service** on Booking Review. Use
**Stop** to close the active session before launching another variant. If
cleanup fails, use **Retry cleanup**; new launches stay blocked until the
current session's cleanup is confirmed.

Managed live launching is Windows-only and requires a private Job Object. If
the host cannot establish or verify ownership, live execution fails closed.
Native POSIX managed launching is deferred because process groups do not
contain all descendants. Saved evidence remains available across platforms,
without live dependencies.

The Explorer uses release-specific Checkout and Booking fixtures so the original
apps and the legacy `inspect_case.py` workflow remain unchanged. The five
fixtures and launcher workflows are based on the source release
`d98f636aaf1a52fadd184270201e6ca88063ef71`. The release Checkout fixture reuses
the identical existing public assets rather than duplicating the video. Live launch
does not recreate historical browser, timing, capture, or environment state.
The optional five-app live browser tests run on Windows when
`ACCESSGRAPH_LIVE_SMOKE=1` is set and the locked installs and Chromium are available.

The sequential launch audit covered all 300 published cases across five
applications: 300 clean launches and 300 seeded launches, for 600 successful
launch-and-stop sessions with verified runtime profiles. It confirmed 386
arrivals at configured workflow routes and 214 Checkout arrivals at Products.
These results establish launch compatibility on the audited implementation
and environment, not exact historical interaction replay, semantic detection
accuracy, or independent fresh-host reproducibility. The subsequent
cleanup corrections have separate regression and representative five-app
browser coverage on Windows, not a second 600-session audit.

### Manual SPA setup

From the repository root, use the matching application directory listed in the
Windows setup above. For example, to start the Booking Scheduler fixture without
the Explorer launcher:

```sh
cd benchmarks/explorer-fixtures/booking-scheduler
npm ci
npm run dev
```

Open the loopback URL printed by Vite and stop the server with Ctrl+C in the
same terminal. This starts the app separately; it does not select or inject a
case-specific seeded profile, navigate the recorded workflow, or replay the
saved evidence. Manual execution on native POSIX was not verified for this
release.

This is a research inspection interface, not a blinded study or evaluation
pipeline. Ground truth describes the targeted condition, not overall
accessibility. Saved evidence can support offline semantic evaluation, but
cannot rescue missed states in end-to-end evaluation. Production validation
PASS results do not measure automated detection accuracy.

See [Implementing benchmark cases](benchmarks/implementing-benchmark-cases.md) before changing a controlled case.

## Tests

Useful non-model checks include:

```powershell
python -m pytest -q tests/test_benchmark_registry_loader.py
python -m pytest -q tests/test_booking_benchmark_scaffolding.py
python -m pytest -q tests/benchmarks/explorer
python -m pytest --collect-only -q
```

Explorer browser tests need Playwright Chromium, but no SPA dependencies. Live
fixture tests also need their app dependencies. Ordinary unit, registry,
crawler, and deterministic recovery tests do not need model-backed confirmation.

## Troubleshooting

### PowerShell blocks virtual-environment activation

From Command Prompt (`cmd.exe`), activate the environment with:

```cmd
.\.venv\Scripts\activate.bat
```

Alternatively, keep PowerShell open and use the virtual-environment interpreter directly without activation:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

### Playwright cannot find Chromium

```powershell
python -m playwright install chromium
```

### The SPA port is already in use

Choose another localhost port and update `start_url` in the local crawler configuration.

### The crawl reaches no useful states

Confirm the configured `url` is reachable, `crawl.scope_policy` permits the intended local navigation, and the state/depth limits are large enough. Inspect the saved run rather than immediately widening crawler behavior.

### A real judgment provider fails

First rerun with `--provider fake`. For OpenAI, verify `OPENAI_API_KEY`, provider name, and model access. For Ollama, verify the local service, base URL, and installed model. Do not report a failed or partial run as an evaluation result.

### Task Manager cannot be started

This is expected for the current repository: no Task Manager SPA package is present. The historical thesis reference does not imply that its source or artifacts are reproducible here.
