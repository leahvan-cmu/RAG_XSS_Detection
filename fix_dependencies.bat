@echo off
setlocal
cd /d "%~dp0"
echo XSStreme dependency setup
echo =========================
echo This creates .venv312 beside this batch file.
echo It installs ChromaDB, Sentence Transformers, Playwright, and checks for Ollama.
echo.

py -3.12 -c "import sys; assert sys.version_info[:2] == (3, 12)" >nul 2>&1
if errorlevel 1 goto missing_python

if exist ".venv312\Scripts\python.exe" goto verify_python
py -3.12 -m venv ".venv312"
if errorlevel 1 goto failed

:verify_python
".venv312\Scripts\python.exe" -c "import sys; assert sys.version_info[:2] == (3, 12), 'Existing .venv312 is not Python 3.12'"
if errorlevel 1 goto wrong_environment

echo Updating pip...
".venv312\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed

echo Installing project dependencies (ChromaDB, Sentence Transformers, Playwright)...
".venv312\Scripts\python.exe" -m pip install --upgrade "chromadb>=1,<2" sentence-transformers pyyaml playwright
if errorlevel 1 goto failed

echo Checking dependencies...
".venv312\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed

echo Checking imports and local Chroma support...
".venv312\Scripts\python.exe" -c "import sys, tempfile, chromadb, yaml; from sentence_transformers import SentenceTransformer; print('Python:', sys.version.split()[0]); print('Chroma:', chromadb.__version__); p = tempfile.mkdtemp(prefix='xsstreme_chroma_check_'); c = chromadb.PersistentClient(path=p); c.create_collection('dependency_check', embedding_function=None); print('Imports and PersistentClient OK.')"
if errorlevel 1 goto failed

echo Installing Playwright Chromium browser...
".venv312\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 goto failed

echo.
echo Checking for Ollama...
where ollama >nul 2>&1
if errorlevel 1 (
    echo Ollama is not installed or not on PATH.
    echo.
    echo Please install Ollama from: https://ollama.com/download
    echo After installing Ollama, reopen a terminal and run:
    echo   ollama pull qwen3:8b
    echo.
    echo You can continue with the Python setup. Ollama is only needed when running the LLM agent.
) else (
    echo Ollama found. Pulling qwen3:8b (this may take a while on first run)...
    ollama pull qwen3:8b
    if errorlevel 1 (
        echo Warning: ollama pull failed. You can run it manually later: ollama pull qwen3:8b
    ) else (
        echo qwen3:8b is ready.
    )
)

".venv312\Scripts\python.exe" -m pip freeze > "requirements-xsstreme.txt"
if errorlevel 1 goto failed

echo.
echo SUCCESS: Dependencies installed in .venv312.
echo Installed versions saved to requirements-xsstreme.txt.
echo.
echo Next steps:
echo   1. Ingest knowledge:  .\.venv312\Scripts\python.exe ingest_knowledge.py
echo   2. Test retrieval:    .\.venv312\Scripts\python.exe ingest_knowledge.py --query "How can textContent prevent DOM-based XSS?"
echo.
echo Plain 'python' may still select a different installation.
echo Add .venv312/ and chroma_db/ to your .gitignore.
echo.
pause
exit /b 0

:missing_python
echo Python 3.12 was not found through the Windows 'py' launcher.
echo Install Python 3.12 with the Python launcher enabled, then rerun this file.
echo Official downloads: https://www.python.org/downloads/windows/
echo No changes were made by this script.
pause
exit /b 1

:wrong_environment
echo.
echo The existing .venv312 folder is not a working Python 3.12 environment.
echo Rename that folder to .venv312-backup and rerun this file.
echo The script has not deleted it.
pause
exit /b 1

:failed
echo.
echo SETUP FAILED. See the error messages above.
echo Copy the error text so we can identify the remaining issue.
echo Your existing global Python installation was not changed.
pause
exit /b 1