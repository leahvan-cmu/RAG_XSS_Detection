# XSStreme RAG XSS Detection

This project combines Playwright browser checks with a local retrieval-augmented generation (RAG) detector. The live scanner runs selected XSS checks against a local DVWA or OWASP Juice Shop instance, records browser evidence, retrieves security guidance from ChromaDB, and asks a local Ollama model to assess the evidence.

The setup instructions target **Ubuntu 20.04**. The installer creates a Python 3.12 virtual environment at `.venv312/`, installs Playwright 1.62.0 with its matched Firefox build, installs Ollama, and downloads `qwen3:8b`.

> Playwright uses the Firefox build installed for the pinned Playwright version. The Firefox already installed on the VM is not the browser used by this scanner.

## Repository files

- `setup_xsstreme_ubuntu.sh` — installs system and Python dependencies, Playwright Firefox, Ollama, and `qwen3:8b`.
- `live_scan.py` — opens Firefox and runs the selected live test against DVWA or Juice Shop.
- `run_dataset.py` — runs the live scan, sends its evidence to the RAG detector, and saves a CSV report.
- `rag_detector.py` — retrieves relevant security passages from ChromaDB and requests an XSS assessment from Ollama.
- `ingest_knowledge.py` — indexes Markdown knowledge files and provides a retrieval query mode.
- `knowledge/` — Markdown security references. The ingester reads `knowledge/*.md` directly; it does not search nested folders.
- `dataset/TestCases.xlsx` — collected test cases. The current live runner does **not** iterate over this workbook; it runs its hard-coded live checks only.
- `results/` — created for the live scan CSV output.

Keep the code, setup script, and `knowledge/` folder together in the project directory.

## Requirements

- Ubuntu 20.04 VM with a graphical desktop session for the visible Firefox browser.
- Internet access and sudo privileges during setup.
- A local DVWA or OWASP Juice Shop test instance running and reachable from the VM.
- Enough disk space for the Python packages, embedding model, Firefox browser, and the multi-gigabyte Qwen model.

## Setup

From the repository directory, run:

```bash
chmod +x setup_xsstreme_ubuntu.sh
./setup_xsstreme_ubuntu.sh
```

The script installs `curl`, CA certificates, and `zstd`; refreshes Ubuntu package indexes; updates `libegl-mesa0` and `libgbm1` together; installs Python 3.12 using `uv`; and creates `.venv312/`. It installs the Python dependencies, pins Playwright to 1.62.0 for Ubuntu 20.04 compatibility, installs Playwright's matched Firefox build and required system libraries, and checks that Firefox can launch headlessly.

The script also installs/starts Ollama, downloads `qwen3:8b` and the `sentence-transformers/all-MiniLM-L6-v2` embedding model, records Python package versions, and ingests `knowledge/*.md` when the folder and ingestion script are present. Look for `SUCCESS: Ubuntu dependencies are ready.` at the end.

If APT reports a Mesa dependency problem, do not remove or downgrade packages manually. The script attempts the paired package update and prints `apt-cache policy` output if Playwright's dependency install still fails. Review the reported installed and candidate versions before changing APT sources or package holds.

## Verify the environment

Use the project interpreter:

```bash
.venv312/bin/python --version
.venv312/bin/python -m playwright install --list
ollama list
```

The installed Qwen model should appear in `ollama list`. The Ollama API is normally available at `http://127.0.0.1:11434`.

## Ingest and query the knowledge base

The setup script ingests the knowledge folder automatically when it finds Markdown files. To rebuild the index after adding, editing, or removing a reference, run:

```bash
.venv312/bin/python ingest_knowledge.py
```

The ingester and detector must use the same configuration:

- Chroma database: `chroma_db/`
- Collection: `xsstreme_knowledge`
- Embedding model: `sentence-transformers/all-MiniLM-L6-v2`

Test retrieval without calling the LLM or opening a browser:

```bash
.venv312/bin/python ingest_knowledge.py --query "How can reflected XSS be prevented?"
```

## Select the Ollama model

The setup script downloads `qwen3:8b`. The detector currently defaults to `llama3.2`, so set `XSS_LLM_MODEL` in the same terminal before running scans:

```bash
export XSS_LLM_MODEL="qwen3:8b"
```

Alternatively, change the default model in `rag_detector.py` to `qwen3:8b`. If Ollama reports that a model is missing, check `ollama list` and confirm that the selected model name matches exactly.

## Run a live scan

Start the selected local lab application first. Then, from the repository directory, set the model variable and run one of these commands.

### DVWA

```bash
export XSS_LLM_MODEL="qwen3:8b"
.venv312/bin/python run_dataset.py --mode live --target dvwa --url http://localhost/DVWA/
```

Firefox opens the DVWA page. Log in, set DVWA Security to **Low**, return to the terminal, and press Enter when prompted. The scanner then tests a predefined reflected-XSS input.

### OWASP Juice Shop

```bash
export XSS_LLM_MODEL="qwen3:8b"
.venv312/bin/python run_dataset.py --mode live --target juice_shop --url http://localhost:3000
```

The scanner runs a predefined DOM-based XSS check using the Juice Shop search route.

The current scanner is a small proof of concept with one hard-coded live check per target. It does not automatically explore the site, iterate through `dataset/TestCases.xlsx`, or compare classical detection, a standard LLM, and RAG on a shared dataset.

## Review results

The runner writes its output to:

```text
results/live_scan_results.csv
```

The CSV includes the test ID, target, XSS category, payload, browser evidence, RAG prediction, explanation, retrieved sources, timing, and proposed remediation. Read `browser_execution_confirmed` separately from `payload_reflected`: seeing a payload marker in the rendered page does not prove that JavaScript executed.

Only run tests against local applications that you own or are authorized to test.

## Evaluation guidance

For valid accuracy and false-positive measurements:

- Keep ground-truth labels and final results out of the model prompt. Use labels only after predictions are recorded for scoring.
- Do not send baseline scanner output to the LLM if you are measuring the LLM or RAG detector independently.
- Run the same verified cases through each method with the same browser conditions and record errors, execution evidence, predictions, and elapsed time.
- Separate successful payload execution from reflection and from a detector's vulnerability prediction.
- Treat generated remediation as a proposal. Review it and retest the application before reporting it as successful.

The current `rag_detector.py` case-context builder still includes `ground_truth` and `expected_behavior` when those fields are present. Remove those fields from model input before using dataset predictions to calculate evaluation metrics. The current live scanner's generated cases do not include these spreadsheet fields.

## Troubleshooting

### Playwright Firefox is missing or fails to launch

Install the browser matching the pinned Playwright version:

```bash
.venv312/bin/python -m playwright install --with-deps firefox
```

Use the `.venv312` interpreter so the command uses the project's pinned Playwright. The live scan opens Firefox visibly; run it from the Ubuntu desktop session rather than a headless terminal without a display.

### Ollama connection or model error

Check the service and model:

```bash
curl -fsS http://127.0.0.1:11434/api/version
ollama list
```

Set the detector model in the same terminal before running it:

```bash
export XSS_LLM_MODEL="qwen3:8b"
```

### Chroma database or collection not found

Reingest the knowledge folder and check the collection/model values above:

```bash
.venv312/bin/python ingest_knowledge.py
```

### Python imports fail

Confirm that you are using the repository environment and inspect installed packages:

```bash
.venv312/bin/python -m pip check
.venv312/bin/python -m pip list
```

## Generated files to ignore

Add these entries to `.gitignore`:

```gitignore
.venv312/
chroma_db/
ollama.log
requirements-xsstreme-installed.txt
ollama-models-installed.txt
results/
__pycache__/
```
