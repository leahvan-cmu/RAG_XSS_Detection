# RAG_XSS_Detection

### Project Overview

This project uses local Markdown security references for retrieval-augmented generation (RAG) and Playwright for browser automation against local test applications such as DVWA and OWASP Juice Shop. The detector retrieves relevant security guidance from ChromaDB and sends the case evidence and retrieved context to a local Ollama LLM for an XSS assessment.

The project uses a dedicated Python 3.12 virtual environment so dependencies stay isolated from system Python.

### Required Files

Place these in the same project directory:

* `knowledge/` — Markdown security references (OWASP XSS Prevention, DOM-based XSS, etc.)
* `fix_dependencies.bat` — Windows dependency setup
* `ingest_knowledge.py` — reads Markdown files, builds the ChromaDB index, and provides a retrieval smoke test
* `rag_detector.py` — retrieves knowledge and runs the LLM-based XSS assessment
* `run_dataset.py` — runs dataset evaluation and, where configured, live scans
* `live_scan.py` — Playwright-based browser scan code, if used by the project
* Your dataset file/folder, such as `dataset/TestCases.xlsx`

## Requirements

* Windows with Python 3.12 and the Python launcher (`py`)
* Internet access on the first setup run (package installation and embedding model download)
* ChromaDB
* Sentence Transformers
* PyYAML
* Ollama Python package
* Playwright (for browser automation)
* Ollama installed system-wide and running for LLM-based detection

Verify Python 3.12 is available:

```powershell
py -3.12 --version
```

## 1. Install All Dependencies

Double-click fix_dependencies.bat or run it from PowerShell:

```powershell
.\fix_dependencies.bat
```

The batch file will:

- Create a clean Python 3.12 virtual environment in .venv312/
- Install ChromaDB, Sentence Transformers, PyYAML, and Playwright
- Download and install the Chromium browser used by Playwright
- Check for Ollama and pull qwen3:8b if Ollama is already installed
- Save the exact package versions to requirements-xsstreme.txt
- Verify that ChromaDB can create a persistent collection

If your current `fix_dependencies.bat` does not install the `ollama` Python package, install it manually in the project environment:

```
.\.venv312\Scripts\python.exe -m pip install ollama
```

Wait for the **SUCCESS** message before continuing. If Python 3.12 is missing, the setup script should print installation instructions and exit.

## 2. Select the Python Environment in VS Code

VS Code may show warnings such as:

```
Import "ollama" could not be resolved
Import "sentence_transformers" could not be resolved
```

These warnings usually mean VS Code is using a different Python interpreter than the project environment, or the packages have not been installed into that environment.

To select the project interpreter:

1. Press Ctrl + Shift + P in VS Code.
2. Choose Python: Select Interpreter.
3. Select the interpreter at .venv312\Scripts\python.exe.
4. If the warnings remain, reload the VS Code window.
   Verify the imports from the project terminal:
   .\.venv312\Scripts\python.exe -c "import ollama, sentence_transformers, chromadb, yaml; print('Imports successful')"
   If an import is missing, install the required packages into the same environment:
   .\.venv312\Scripts\python.exe -m pip install ollama sentence-transformers chromadb PyYAML

## 3. Ingest the Knowledge Folder

From the project directory run:

```powershell
.\.venv312\Scripts\python.exe ingest_knowledge.py
```

The script:

- Reads all .md files directly inside knowledge/
- Extracts YAML front-matter (if present)
- Splits content into sections while preserving code blocks
- Embeds overlapping windows with sentence-transformers/all-MiniLM-L6-v2 (runs on CPU; the model downloads automatically the first time)
- Stores everything in a local ChromaDB database at chroma_db/
- Uses the collection name xsstreme_knowledge
- Updates existing records and removes outdated ones on subsequent runs

The embedding model downloads automatically the first time and runs on CPU. Ollama does not need to be running during ingestion.

## 4. Verify Retrieval

Test whether the knowledge base returns relevant material:

```
.\.venv312\Scripts\python.exe ingest_knowledge.py --query "How can textContent prevent DOM-based XSS?"
```

The output should show source filenames, section headings, and retrieved passages. This tests retrieval only. It does not call the LLM or interact with a browser.

## 5. Ollama / LLM Setup

Install Ollama from [ollama.com/download](https://ollama.com/download), then open a terminal and pull the model used by `rag_detector.py`.

The current detector defaults to `llama3.2`:

```
ollama pull llama3.2
```

If your setup batch file pulls `qwen3:8b` instead, either pull `llama3.2` as above or set the environment variable to use the installed Qwen model:

```
$env:XSS_LLM_MODEL = "qwen3:8b"
```

That setting applies to commands launched from the same PowerShell session. The Ollama application/server must be running before you execute LLM-based detection.

If Ollama was not installed when you ran the batch file, install it from https://ollama.com/download, then pull the model:

```powershell
ollama pull qwen3:8b
```

The batch file will automatically pull the model on future runs once Ollama is on your PATH.

## 6. Run Dataset Evaluation

Make sure the dataset path in `run_dataset.py` matches the location of your test cases. For example, if the file is stored in `dataset/TestCases.xlsx`, set the dataset path to that location.

Run the dataset mode:

```
.\.venv312\Scripts\python.exe run_dataset.py --mode dataset
```

The detector uses the case details, retrieved knowledge, and evidence to return a prediction, explanation, and remediation suggestions. Do not include ground-truth labels or evaluation results in the model prompt, since that would leak the expected answer into the evaluation.

## 7. Browser Automation with Playwright

Playwright is used to control a browser for testing a local lab application. Install Chromium if it is not already installed:

```
.\.venv312\Scripts\python.exe -m playwright install chromium
```

Use the same `.venv312` environment for ingestion, dataset evaluation, and Playwright scripts:

```
.\.venv312\Scripts\python.exe your_agent_script.py
```

Only run live tests against applications you own or are authorized to test, such as your local DVWA or Juice Shop lab.

## 8. Updating the Knowledge Base

After adding, editing, or deleting Markdown files in knowledge/, run ingestion again:

.\.venv312\Scripts\python.exe ingest_knowledge.py

The collection is synchronized to the current contents of the knowledge folder. Keep test-case answers, ground-truth labels, and evaluation results outside knowledge/.

## Troubleshooting

Chroma collection or embedding model mismatch

ingest_knowledge.py and rag_detector.py must use the same settings:

Database: chroma_db

Collection: xsstreme_knowledge

Embedding model: sentence-transformers/all-MiniLM-L6-v2
If these settings change, re-ingest the knowledge base using the matching embedding model and update the detector settings as well.
Chroma database or collection not found
Run ingestion first:
.\.venv312\Scripts\python.exe ingest_knowledge.py
Make sure the scripts are using the same project directory and database path.
Ollama connection or model error
Confirm Ollama is installed and running, then verify the model is available:
ollama list
ollama pull llama3.2
If using a different model, set XSS_LLM_MODEL to that model's exact name.
Python imports unresolved in VS Code
Select .venv312\Scripts\python.exe as the VS Code interpreter and install packages into that environment. The Python package import is sentence_transformers (underscore), although the package name used with pip is sentence-transformers (hyphen).

## Important Evaluation Notes

* RAG is retrieval-augmented generation, not model fine-tuning. The Markdown files form the searchable knowledge base.
* The LLM should assess evidence without seeing ground-truth labels or final evaluation results.
* A reflected payload is not by itself proof of XSS execution. Record reflection and browser execution as separate observations.
* Remediation output is a proposed fix. Do not overwrite the original application code automatically, and retest any proposed change before describing it as verified.
