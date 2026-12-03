#!/usr/bin/env bash
set -Eeuo pipefail

# Run from any directory; files and venv are placed beside this script.
ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"
STEP="starting"
VENV="$ROOT_DIR/.venv312"
PY="$VENV/bin/python"
OLLAMA_MODEL="qwen3:8b"

fail() {
  status=$?
  echo >&2
  echo "SETUP FAILED during: ${STEP}" >&2
  echo "Review the error above, fix it, then rerun this script." >&2
  exit "${status:-1}"
}
trap fail ERR

info() { printf '\n==> %s\n' "$1"; }

if [[ ! -f /etc/os-release ]] || ! grep -qi '^ID=ubuntu' /etc/os-release; then
  echo "This installer is for Ubuntu Linux." >&2
  exit 1
fi

info "XSStreme Ubuntu setup"
echo "Installs Python 3.12, ChromaDB, sentence-transformers, Playwright/Chromium, pandas, Ollama, and ${OLLAMA_MODEL}."
echo "Internet access and sudo privileges are required. The model download is several GB."

STEP="installing system prerequisites"
if ! command -v curl >/dev/null 2>&1 || ! dpkg-query -W -f='${Status}' ca-certificates 2>/dev/null | grep -q 'install ok installed'; then
  sudo apt-get update
  sudo apt-get install -y curl ca-certificates
fi

STEP="installing uv and Python 3.12"
export UV_INSTALL_DIR="$HOME/.local/bin"
if ! command -v uv >/dev/null 2>&1; then
  if [[ -x "$UV_INSTALL_DIR/uv" ]]; then
    export PATH="$UV_INSTALL_DIR:$PATH"
  else
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$UV_INSTALL_DIR:$HOME/.cargo/bin:$PATH"
  fi
fi
command -v uv >/dev/null
uv python install 3.12

STEP="creating Python virtual environment"
if [[ -x "$PY" ]]; then
  "$PY" -c 'import sys; assert sys.version_info[:2] == (3, 12), "Existing .venv312 is not Python 3.12; rename it and rerun."'
else
  uv venv --python 3.12 "$VENV"
fi

STEP="installing Python project dependencies"
uv pip install --python "$PY" \
  'chromadb>=1,<2' sentence-transformers pyyaml playwright pandas openpyxl ollama requests pip
uv pip check --python "$PY"

STEP="installing Chromium and its Ubuntu system libraries"
# Playwright's --with-deps uses apt and sudo to install the OS libraries it needs.
"$PY" -m playwright install --with-deps chromium

STEP="checking Python packages, Chroma, and Playwright"
"$PY" - <<'PY'
import tempfile
import chromadb, yaml, ollama, requests, pandas, openpyxl
from sentence_transformers import SentenceTransformer
from playwright.sync_api import sync_playwright
print("Python packages imported; Chroma:", chromadb.__version__)
with tempfile.TemporaryDirectory(prefix="xsstreme_chroma_check_") as directory:
    client = chromadb.PersistentClient(path=directory)
    client.create_collection("dependency_check", embedding_function=None)
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    page = browser.new_page()
    page.set_content("<title>XSStreme setup</title>")
    assert page.title() == "XSStreme setup"
    browser.close()
print("Chroma PersistentClient and Playwright Chromium check passed.")
PY

STEP="downloading local embedding model"
"$PY" - <<'PY'
from sentence_transformers import SentenceTransformer
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
assert model.encode(["XSStreme setup"]).shape[0] == 1
print("Local embedding model is ready.")
PY

STEP="installing Ollama"
if ! command -v ollama >/dev/null 2>&1; then
  curl -fsSL https://ollama.com/install.sh | sh
fi
command -v ollama >/dev/null

STEP="starting Ollama service"
if command -v systemctl >/dev/null 2>&1 && systemctl is-system-running >/dev/null 2>&1; then
  sudo systemctl enable --now ollama
elif ! curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  # Fallback for Ubuntu environments without systemd (for example, some containers/WSL setups).
  nohup ollama serve > "$ROOT_DIR/ollama.log" 2>&1 &
fi

for attempt in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
curl -fsS http://127.0.0.1:11434/api/version >/dev/null

STEP="downloading ${OLLAMA_MODEL}"
ollama pull "$OLLAMA_MODEL"
ollama show "$OLLAMA_MODEL" >/dev/null
ollama list > "$ROOT_DIR/ollama-models-installed.txt"

STEP="recording installed Python package versions"
"$PY" -m pip freeze > "$ROOT_DIR/requirements-xsstreme-installed.txt"

if [[ -f "$ROOT_DIR/ingest_knowledge.py" ]] && compgen -G "$ROOT_DIR/knowledge/*.md" >/dev/null; then
  STEP="ingesting knowledge folder"
  "$PY" "$ROOT_DIR/ingest_knowledge.py"
else
  echo
  echo "Skipping ingestion: ingest_knowledge.py and/or knowledge/*.md is not beside this script yet."
fi

trap - ERR
echo
echo "SUCCESS: Ubuntu dependencies are ready."
echo "Python environment: $VENV"
echo "Ollama model: $OLLAMA_MODEL"
echo "Python package versions: requirements-xsstreme-installed.txt"
echo
echo "Run project scripts with:"
echo "  .venv312/bin/python ingest_knowledge.py"
echo "Test retrieval with:"
echo "  .venv312/bin/python ingest_knowledge.py --query 'How can textContent prevent DOM-based XSS?'"
echo
echo "Add .venv312/, chroma_db/, and ollama.log to .gitignore."
echo "This installs the tooling and model; it does not install DVWA or implement the AI/browser agent."
