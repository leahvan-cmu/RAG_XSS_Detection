# XSStreme RAG XSS Detection

This project combines Playwright browser checks with a local retrieval-augmented generation (RAG) detector. The live scanner runs selected XSS checks against a local DVWA or OWASP Juice Shop instance, records browser evidence, retrieves security guidance from ChromaDB, and asks a local Ollama model to assess the evidence.

The setup instructions target **Ubuntu 20.04**. The installer creates a Python 3.12 virtual environment at `.venv312/`, installs Playwright 1.62.0 with its matched Firefox build, installs Ollama, and downloads `qwen3:8b`.

> Playwright uses the Firefox build installed for the pinned Playwright version. The Firefox already installed on the VM is not the browser used by this scanner.

## Repository files

- `setup_xsstreme_ubuntu.sh` — installs system and Python dependencies, Playwright Firefox, Ollama, and `qwen3:8b`.
- `live_scan.py` — opens Firefox and runs the selected live test against DVWA or Juice Shop.
- `run_dataset.py` — runs either a one-case live demo or the workbook-backed DVWA test set, sends observed evidence to the RAG detector, and saves CSV results.
- `rag_detector.py` — retrieves relevant security passages from ChromaDB and requests an XSS assessment from Ollama.
- `ingest_knowledge.py` — indexes Markdown knowledge files and provides a retrieval query mode.
- `knowledge/` — Markdown security references. The ingester reads `knowledge/*.md` directly; it does not search nested folders.
- `dataset/TestCases.xlsx` — workbook used by dataset mode. The runner loads DVWA cases XSS_003–XSS_020 (18 cases: six each for reflected, stored, and DOM XSS; paired Low and Impossible security levels).
- `results/` — created for the live scan CSV output.

Keep the code, setup script, and `knowledge/` folder together in the project directory.

## Requirements

- Ubuntu 20.04 VM with a graphical desktop session for the visible Firefox browser.
- Internet access and sudo privileges during setup.
- A local DVWA or OWASP Juice Shop test instance running and reachable from the VM.
- Enough disk space for the Python packages, embedding model, Firefox browser, and the multi-gigabyte Qwen model.
- At least 8Gb of RAM

## Setup

From the repository directory, run:

```bash
chmod +x setup_xsstreme_ubuntu.sh
./setup_xsstreme_ubuntu.sh
```

If you encounter the bash\r error, run:

```bash
sed -i 's/\r$//' setup_xsstreme_ubuntu.sh
```

Then re-run the previous terminal commands.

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

### DVWA workbook (18 cases)

```bash
export XSS_LLM_MODEL="qwen3:8b"
.venv312/bin/python run_dataset.py --mode dataset --target dvwa --url http://localhost/DVWA/
```

The scanner opens Firefox. Log in to DVWA when prompted. It then changes the security level per workbook row and runs the row’s reflected, stored, or DOM input. Stored-XSS testing clears the entire DVWA guestbook between cases and once at the end; the script asks you to type `CLEAR` first. Use a disposable DVWA database.

To run a type or selected IDs only:

```Shell
.venv312/bin/python run_dataset.py --mode dataset --target dvwa --url http://localhost/DVWA/ --test-id XSS_009 XSS_010
```

Stored XSS 

```Shell
.venv312/bin/python run_dataset.py --mode dataset --target dvwa --url http://localhost/DVWA/ --xss-type Stored
```

DOM XSS

```Shell
.venv312/bin/python run_dataset.py --mode dataset --target dvwa --url http://localhost/DVWA/ --xss-type DOM
```

Reflected XSS

```Shell
.venv312/bin/python run_dataset.py --mode dataset --target dvwa --url http://localhost/DVWA/ --xss-type Reflected
```


### One-case DVWA demo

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

Dataset mode runs the spreadsheet cases against DVWA in workbook order. Use `--xss-type` or `--test-id` to run a subset and get more focused payload variety. It does not automatically explore the site or yet compare a classical detector, standard LLM, and RAG side by side.

## Review results

Dataset mode writes `results/dataset_scan_results.csv`; one-case live mode writes `results/live_scan_results.csv`.

The CSV includes the test ID, target, XSS category, payload, browser evidence, RAG prediction, explanation, retrieved sources, timing, and proposed remediation. Read `browser_execution_confirmed` separately from `payload_reflected`: seeing a payload marker in the rendered page does not prove that JavaScript executed.

Only run tests against local applications that you own or are authorized to test.

## Evaluation guidance

For valid accuracy and false-positive measurements:

- Keep ground-truth labels and final results out of the model prompt. Use labels only after predictions are recorded for scoring.
- Do not send baseline scanner output to the LLM if you are measuring the LLM or RAG detector independently.
- Run the same verified cases through each method with the same browser conditions and record errors, execution evidence, predictions, and elapsed time.
- Separate successful payload execution from reflection and from a detector's vulnerability prediction.
- Treat generated remediation as a proposal. Review it and retest the application before reporting it as successful.

Dataset ground truth and expected behavior are retained in the output CSV for later scoring, but the runner sends the detector only an explicit allowlist of observed evidence fields. Do not add labels or baseline results to that detector input.

## Troubleshooting

### Dataset output says “Needs review” or the endpoint redirects to login

Confirm that you logged in through the Firefox window opened by the scanner and that the base URL points to the DVWA root. The scanner verifies each selected security level in DVWA before submitting the case.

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
