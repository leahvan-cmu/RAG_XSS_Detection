# RAG_XSS_Detection

# Knowledge Base & Agent Setup

We use local Markdown security references for retrieval-augmented generation (RAG) and Playwright for browser automation against a local test application (e.g. DVWA). All heavy dependencies are installed into a dedicated Python 3.12 virtual environment so the project stays isolated from your system Python.

## Required Files

Place these in the same project directory:

- `knowledge/` — Markdown reference documents (OWASP XSS Prevention, DOM-based XSS, etc.)
- `fix_dependencies.bat` — Windows one-click dependency setup
- `ingest_knowledge.py` — Ingestion and retrieval script
- Your agent / Playwright code

## Requirements

- Windows with Python 3.12 and the Python launcher (`py`)
- Internet access on the first run (package installs + embedding model download + optional Ollama model pull)

  - ChromeDB
  - Playwright
  - Sentence Transformers
  - PyYAML
- Optional but recommended: [Ollama](https://ollama.com/download) installed system-wide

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
-  Install ChromaDB, Sentence Transformers, PyYAML, and Playwright
- Download and install the Chromium browser used by Playwright
- Check for Ollama and pull qwen3:8b if Ollama is already installed
- Save the exact package versions to requirements-xsstreme.txt
- Verify that ChromaDB can create a persistent collection

Wait for the **SUCCESS** message before continuing. The window will stay open so you can read the output.

If Python 3.12 is missing, the script prints installation instructions and exits without making changes.
## 2. Ingest the Knowledge Folder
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

Ollama and Qwen do not need to be running during ingestion.

## 3. Verify Retrieval
```powershell
.\.venv312\Scripts\python.exe ingest_knowledge.py --query "How can textContent prevent DOM-based XSS?"
```
You should see matching source filenames, section headings, and retrieved passages. This only tests retrieval — it does not call the LLM or interact with a browser.

## 4. Browser Automation with Playwright
Playwright is already installed by fix_dependencies.bat. It is used to control a real browser when the LLM agent interacts with the test application.

If you ever need to reinstall the browser only:
```powershell
.\.venv312\Scripts\python.exe -m playwright install chromium
```
The same .venv312 environment is used for both knowledge ingestion and the Playwright agent. Always launch agent scripts with:
```powershell
.\.venv312\Scripts\python.exe your_agent_script.py
```
## 5. Ollama / Qwen
If Ollama was not installed when you ran the batch file, install it from https://ollama.com/download, then pull the model:
```powershell
ollama pull qwen3:8b
```
The batch file will automatically pull the model on future runs once Ollama is on your PATH.

**Updating the Knowledge Base**

After adding, editing, or deleting Markdown files in knowledge/, simply re-run:
```powershell
.\.venv312\Scripts\python.exe ingest_knowledge.py
```
The collection is synchronized to the current contents of the folder. Keep test-case answers, ground-truth labels, and evaluation results outside knowledge/.


