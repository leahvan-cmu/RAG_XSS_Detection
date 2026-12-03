# RAG_XSS_Detection

## Project Overview

This project uses local Markdown security references for retrieval-augmented generation (RAG) and Playwright for browser automation against local test applications such as DVWA and OWASP Juice Shop. The detector retrieves relevant security guidance from ChromaDB and sends the case evidence and retrieved context to a local Ollama LLM for an XSS assessment.

The project uses a dedicated Python 3.12 virtual environment so dependencies stay isolated from system Python.

## Required Files

Keep these files and folders in the project directory:

- `knowledge/` — Markdown security references (OWASP XSS Prevention, DOM-based XSS, etc.)
- `fix_dependencies.bat` — Windows dependency setup
- `ingest_knowledge.py` — reads Markdown files, builds the ChromaDB index, and provides a retrieval smoke test
- `rag_detector.py` — retrieves knowledge and runs the LLM-based XSS assessment
- `run_dataset.py` — runs the live scan workflow
- `live_scan.py` — Playwright-based browser scan code, if used by the project
- Your dataset file/folder, such as `dataset/TestCases.xlsx`

## Requirements

- Windows with Python 3.12 and the Python launcher (`py`)
- Internet access on the first setup run (package installation and embedding model download)
- ChromaDB
- Sentence Transformers
- PyYAML
- Ollama Python package
- Playwright (for browser automation)
- Ollama installed system-wide and running for LLM-based detection

Verify Python 3.12 is available:

```powershell
py -3.12 --version
```

## 1. Install Dependencies

Double-click `fix_dependencies.bat` or run it from PowerShell:

```powershell
.\fix_dependencies.bat
```

The batch file should:

- Create a clean Python 3.12 virtual environment in `.venv312/`
- Install ChromaDB, Sentence Transformers, PyYAML, and Playwright
- Install the Ollama Python client (`ollama`)
- Download and install the Chromium browser used by Playwright
- Check for Ollama and pull the configured LLM model if Ollama is already installed
- Save package versions to `requirements-xsstreme.txt`
- Verify ChromaDB can create a persistent collection

If your current `fix_dependencies.bat` does not install the `ollama` Python package, install it manually in the project environment:

```powershell
.\.venv312\Scripts\python.exe -m pip install ollama
```

Wait for the **SUCCESS** message before continuing. If Python 3.12 is missing, the setup script should print installation instructions and exit.

## 2. Select the Python Environment in VS Code

VS Code may show warnings such as:

```text
Import "ollama" could not be resolved
Import "sentence_transformers" could not be resolved
```

These warnings usually mean VS Code is using a different Python interpreter than the project environment, or the packages have not been installed into that environment.

To select the project interpreter:

1. Press `Ctrl + Shift + P` in VS Code.
2. Choose **Python: Select Interpreter**.
3. Select the interpreter at `.venv312\Scripts\python.exe`.
4. If the warnings remain, reload the VS Code window.

Verify the imports from the project terminal:

```powershell
.\.venv312\Scripts\python.exe -c "import ollama, sentence_transformers, chromadb, yaml; print('Imports successful')"
```

If an import is missing, install the required packages into the same environment:

```powershell
.\.venv312\Scripts\python.exe -m pip install ollama sentence-transformers chromadb PyYAML
```

## 3. Ingest the Knowledge Folder

Place the Markdown reference files directly inside `knowledge/`. The ingestion script currently searches for `.md` files in that folder. If your knowledge files are stored in subfolders, update the script to use recursive file searching (`rglob('*.md')`).

Run:

```powershell
.\.venv312\Scripts\python.exe ingest_knowledge.py
```

The script:

- Reads Markdown files from `knowledge/`
- Extracts YAML front matter, if present
- Splits content into sections while preserving fenced code blocks
- Creates overlapping embedding windows using `sentence-transformers/all-MiniLM-L6-v2`
- Stores the vectors in the persistent ChromaDB database at `chroma_db/`
- Uses the collection name `xsstreme_knowledge`
- Updates existing records and removes outdated records on subsequent runs

The embedding model downloads automatically the first time and runs on CPU. Ollama does not need to be running during ingestion.

## 4. Verify Retrieval

Test whether the knowledge base returns relevant material:

```powershell
.\.venv312\Scripts\python.exe ingest_knowledge.py --query "How can textContent prevent DOM-based XSS?"
```

The output should show source filenames, section headings, and retrieved passages. This tests retrieval only. It does not call the LLM or interact with a browser.

## 5. Ollama / LLM Setup

Install Ollama from [ollama.com/download](https://ollama.com/download), then open a terminal and pull the model used by `rag_detector.py`.

The current detector defaults to `llama3.2`:

```powershell
ollama pull llama3.2
```

If your setup batch file pulls `qwen3:8b` instead, either pull `llama3.2` as above or set the environment variable to use the installed Qwen model:

```powershell
$env:XSS_LLM_MODEL = "qwen3:8b"
```

That setting applies to commands launched from the same PowerShell session. The Ollama application/server must be running before you execute LLM-based detection.

## 6. Run a Live Scan (Step by Step)

The current `run_dataset.py` workflow is for live scanning. Run these steps in order from the project folder.

### Step 1: Start Ollama

Make sure the Ollama application/server is running and that the model configured for `rag_detector.py` is installed. The default model is `llama3.2`:

```powershell
ollama list
```

If it is not installed, pull it:

```powershell
ollama pull llama3.2
```

If you are using a different model, set its name in the same PowerShell window before running the scanner. For example:

```powershell
$env:XSS_LLM_MODEL = "qwen3:8b"
```

### Step 2: Ingest the knowledge folder

Before the first scan, build the ChromaDB knowledge base from the Markdown files in `knowledge/`:

```powershell
.\.venv312\Scripts\python.exe ingest_knowledge.py
```

This creates or updates `chroma_db/` and the `xsstreme_knowledge` collection. The RAG detector retrieves from this database during the scan.

### Step 3: (Optional) Check retrieval

You can test that the knowledge base is returning relevant passages:

```powershell
.\.venv312\Scripts\python.exe ingest_knowledge.py --query "How can reflected XSS be prevented?"
```

This checks retrieval only. It does not run the LLM or open a browser.

### Step 4: Run the live scan

For DVWA:

```powershell
.\.venv312\Scripts\python.exe run_dataset.py --mode live --target dvwa --url http://localhost/DVWA/
```

For OWASP Juice Shop:

```powershell
.\.venv312\Scripts\python.exe run_dataset.py --mode live --target juice_shop --url http://localhost:3000
```

Use the URL and port that match your local installation. The Playwright browser will open. For DVWA, log in when prompted and set the DVWA security level to **Low** for this test. Let the scan finish.

### Step 5: Check the results

The scanner saves its output to:

```text
results/live_scan_results.csv
```

Review the prediction, explanation, evidence, retrieved sources, and remediation suggestions. Reflection and confirmed browser execution are recorded separately; a payload appearing in the page does not automatically mean it executed as XSS.

Only run live tests against applications you own or are authorized to test, such as your local DVWA or Juice Shop lab.

## 7. Browser Automation with Playwright

Playwright controls the browser used by the live scanner. Install Chromium if it is not already installed:

```powershell
.\.venv312\Scripts\python.exe -m playwright install chromium
```

Use the same `.venv312` environment for ingestion, the RAG detector, and Playwright scripts.

## 8. Updating the Knowledge Base

After adding, editing, or deleting Markdown files in `knowledge/`, run ingestion again:

```powershell
.\.venv312\Scripts\python.exe ingest_knowledge.py
```

The collection is synchronized to the current contents of the knowledge folder. Keep test-case answers, ground-truth labels, and evaluation results outside `knowledge/`.

## Troubleshooting

### Chroma collection or embedding model mismatch

`ingest_knowledge.py` and `rag_detector.py` must use the same settings:

- Database: `chroma_db`
- Collection: `xsstreme_knowledge`
- Embedding model: `sentence-transformers/all-MiniLM-L6-v2`

If these settings change, re-ingest the knowledge base using the matching embedding model and update the detector settings as well.

### Chroma database or collection not found

Run ingestion first:

```powershell
.\.venv312\Scripts\python.exe ingest_knowledge.py
```

Make sure the scripts are using the same project directory and database path.

### Ollama connection or model error

Confirm Ollama is installed and running, then verify the model is available:

```powershell
ollama list
ollama pull llama3.2
```

If using a different model, set `XSS_LLM_MODEL` to that model's exact name.

### Python imports unresolved in VS Code

Select `.venv312\Scripts\python.exe` as the VS Code interpreter and install packages into that environment. The Python package import is `sentence_transformers` (underscore), although the package name used with pip is `sentence-transformers` (hyphen).

## Important Evaluation Notes

- RAG is retrieval-augmented generation, not model fine-tuning. The Markdown files form the searchable knowledge base.
- The LLM should assess evidence without seeing ground-truth labels or final evaluation results.
- A reflected payload is not by itself proof of XSS execution. Record reflection and browser execution as separate observations.
- Remediation output is a proposed fix. Do not overwrite the original application code automatically, and retest any proposed change before describing it as verified.
