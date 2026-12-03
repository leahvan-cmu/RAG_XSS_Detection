# RAG_XSS_Detection

## Project Overview

This project uses local Markdown security references for retrieval-augmented generation (RAG) and Playwright browser automation to test local applications such as DVWA and OWASP Juice Shop. The detector retrieves relevant security guidance from ChromaDB and sends the case evidence and retrieved context to a local Ollama LLM for an XSS assessment.

This setup guide is for **Ubuntu Linux**. The Ubuntu dependency script replaces the Windows `.bat` setup process and creates a Python 3.12 environment named `.venv312`.

## Required Files and Folders

Keep these files and folders in the project directory:

- `setup_xsstreme_ubuntu.sh` — installs the Ubuntu dependencies and configured Ollama model
- `knowledge/` — Markdown security references
- `ingest_knowledge.py` — indexes Markdown references into ChromaDB and supports retrieval testing
- `rag_detector.py` — retrieves knowledge and runs the LLM-based XSS assessment
- `run_dataset.py` — runs the live scanning workflow
- `live_scan.py` — Playwright browser scan code
- `results/` — live scan output directory, created by the scanner if needed

The setup script expects the project files and `knowledge/*.md` files to be beside the script. It searches for Markdown files directly inside `knowledge/`, not nested subfolders.

## Requirements

- Ubuntu Linux
- Internet access
- sudo privileges
- Local test applications (DVWA and/or OWASP Juice Shop) already installed and running

The setup script installs Python 3.12 using `uv`, creates `.venv312/`, installs the Python dependencies, installs Playwright Chromium and its Ubuntu system libraries, installs Ollama, and downloads the `qwen3:8b` model. It also downloads the `sentence-transformers/all-MiniLM-L6-v2` embedding model and checks that the main packages and browser work.

The Qwen model download is several GB and requires internet access.

## 1. Run the Ubuntu Setup Script

Open a terminal and change to the project directory. Make the script executable and run it:

```bash
chmod +x setup_xsstreme_ubuntu.sh
./setup_xsstreme_ubuntu.sh
```

The script determines its own directory, so it can be launched from another working directory as well. It requires sudo access for Ubuntu packages and Playwright system dependencies.

The script performs these setup tasks:

1. Installs `curl` and certificate prerequisites if needed.
2. Installs `uv` and Python 3.12.
3. Creates or checks the `.venv312/` virtual environment.
4. Installs ChromaDB, Sentence Transformers, PyYAML, Playwright, pandas, openpyxl, Ollama, requests, and pip.
5. Installs Chromium and required Ubuntu libraries for Playwright.
6. Checks package imports, ChromaDB persistence, and a headless Chromium launch.
7. Downloads and verifies the local sentence-transformer embedding model.
8. Installs Ollama if needed, starts its service, and pulls `qwen3:8b`.
9. Saves installed Python package versions to `requirements-xsstreme-installed.txt`.
10. If `ingest_knowledge.py` and at least one `knowledge/*.md` file are present, automatically runs the ingestion script.

At the end, look for the `SUCCESS: Ubuntu dependencies are ready.` message. If setup fails, the script prints the step where it stopped. Fix the reported issue and rerun the script.

## 2. Verify the Python Environment

The Ubuntu virtual environment uses this Python path:

```bash
.venv312/bin/python
```

Check the installed Python version:

```bash
.venv312/bin/python --version
```

You can activate the environment for a terminal session:

```bash
source .venv312/bin/activate
```

After activation, commands can use `python` and `pip`. Otherwise, use `.venv312/bin/python` explicitly to ensure the project uses the correct environment.

## 3. Ingest the Knowledge Folder

The setup script automatically ingests the knowledge folder if `ingest_knowledge.py` and Markdown files in `knowledge/` are present when setup runs.

To run ingestion manually, or after adding/editing/deleting reference files, use:

```bash
.venv312/bin/python ingest_knowledge.py
```

The ingestion script reads the Markdown references, extracts YAML front matter if present, splits content into sections while preserving fenced code blocks, creates overlapping embedding windows, and stores the embeddings in ChromaDB.

The project should use these matching settings in both `ingest_knowledge.py` and `rag_detector.py`:

- Database: `chroma_db/`
- Collection: `xsstreme_knowledge`
- Embedding model: `sentence-transformers/all-MiniLM-L6-v2`

The embedding model runs locally on CPU. Ollama is not needed to ingest or retrieve the Markdown documents.

## 4. Test Knowledge Retrieval

To check that the knowledge base returns relevant passages:

```bash
.venv312/bin/python ingest_knowledge.py --query "How can textContent prevent DOM-based XSS?"
```

This is a retrieval smoke test. It displays relevant source passages but does not run the LLM or open a browser.

## 5. Check Ollama and the LLM Model

The Ubuntu setup script installs and starts Ollama and pulls `qwen3:8b`.

Check that the model is available:

```bash
ollama list
```

The setup script is configured for `qwen3:8b`. If `rag_detector.py` supports the `XSS_LLM_MODEL` environment variable, set it in the same terminal before running the detector:

```bash
export XSS_LLM_MODEL="qwen3:8b"
```

Ollama normally listens locally at `http://127.0.0.1:11434`. The setup script also saves the model list to `ollama-models-installed.txt`.

## 6. Run a Live Scan (Step by Step)

Run these commands from the project directory. Ensure your local DVWA or Juice Shop instance is running and reachable from Ubuntu.

### Step 1: Confirm Ollama is running

```bash
ollama list
```

If the model is not listed, pull it:

```bash
ollama pull qwen3:8b
```

### Step 2: Ensure the knowledge base is ingested

The setup script may have already ingested the knowledge folder. To ensure the index is current, run:

```bash
.venv312/bin/python ingest_knowledge.py
```

Run this again whenever you add, edit, or remove Markdown files in `knowledge/`.

### Step 3: (Optional) Test retrieval

```bash
.venv312/bin/python ingest_knowledge.py --query "How can reflected XSS be prevented?"
```

### Step 4: Run the live scan

For DVWA:

```bash
.venv312/bin/python run_dataset.py --mode live --target dvwa --url http://localhost/DVWA/
```

For OWASP Juice Shop:

```bash
.venv312/bin/python run_dataset.py --mode live --target juice_shop --url http://localhost:3000
```

Use the URL and port for your local installation. Playwright opens a browser for the test. For DVWA, log in when prompted and set the DVWA security level to **Low** for this test.

### Step 5: Review the results

The scanner saves its output to:

```text
results/live_scan_results.csv
```

Review the prediction, explanation, evidence, retrieved sources, and remediation suggestions. Payload reflection and confirmed browser execution should be considered separate observations. A payload appearing in the page does not by itself prove that XSS executed.

Only run live tests against applications you own or are authorized to test, such as your local DVWA or Juice Shop lab.

## 7. Update the Knowledge Base

When you add, edit, or delete Markdown references, rerun:

```bash
.venv312/bin/python ingest_knowledge.py
```

Keep test-case answers, ground-truth labels, and evaluation results outside the `knowledge/` folder so they are not retrieved as reference material during detection.

## Troubleshooting

### Setup script fails

The script reports the setup step that failed. Check the error above that message, resolve it, and rerun:

```bash
./setup_xsstreme_ubuntu.sh
```

### Chroma database or collection not found

Run ingestion and verify that both scripts use the same project directory and Chroma settings:

```bash
.venv312/bin/python ingest_knowledge.py
```

### Ollama connection or model error

Check that Ollama is running and that `qwen3:8b` is installed:

```bash
ollama list
```

The local Ollama API should be reachable at `http://127.0.0.1:11434`.

### Playwright or Chromium error

Rerun the browser installation step:

```bash
.venv312/bin/python -m playwright install --with-deps chromium
```

### Python imports fail

Use the project interpreter and install packages into the same environment:

```bash
.venv312/bin/python -m pip install ollama sentence-transformers chromadb PyYAML playwright pandas openpyxl requests
```

## Important Evaluation Notes

- RAG is retrieval-augmented generation, not model fine-tuning. The Markdown files form the searchable knowledge base.
- The LLM should assess the evidence without seeing ground-truth labels or final evaluation results.
- A reflected payload is not by itself proof of XSS execution. Record reflection and browser execution separately.
- Remediation output is a proposed fix. Do not automatically overwrite application code, and retest a proposed change before calling it verified.

## Git Ignore

The setup script recommends excluding generated environments, databases, and logs from version control. Add these entries to `.gitignore`:

```gitignore
.venv312/
chroma_db/
ollama.log
requirements-xsstreme-installed.txt
ollama-models-installed.txt
```
