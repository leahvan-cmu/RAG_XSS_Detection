#!/usr/bin/env bash
set -Eeuo pipefail

# Run from any directory; files and venv are placed beside this script.
ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"
STEP="starting"
VENV="$ROOT_DIR/.venv312"
PY="$VENV/bin/python"
OLLAMA_MODEL="qwen3:8b"
# Playwright 1.63 dropped Ubuntu 20.04 support. Pin 1.62.0 and its bundled Firefox.
PLAYWRIGHT_VERSION="1.62.0"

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
echo "Installs Python 3.12, ChromaDB, sentence-transformers, Playwright ${PLAYWRIGHT_VERSION}/Firefox, pandas, Ollama, and ${OLLAMA_MODEL}."
echo "Internet access and sudo privileges are required. The model download is several GB."

STEP="refreshing Ubuntu package indexes"
# Refresh on every run; stale or mixed package indexes can select incompatible Mesa libraries.
sudo apt-get update

STEP="installing system prerequisites"
# zstd is required by the current Ollama installer to extract its Linux package.
sudo apt-get install -y curl ca-certificates zstd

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
  'chromadb>=1,<2' sentence-transformers pyyaml "playwright==${PLAYWRIGHT_VERSION}" pandas openpyxl ollama requests pip
uv pip check --python "$PY"

STEP="repairing Ubuntu package dependencies before Firefox setup"
# Recover interrupted package installs before Playwright asks apt for browser libraries.
sudo apt-get --fix-broken install -y

STEP="upgrading the matching Mesa libraries"
# Focal offers the same candidate version for both; upgrade them together to avoid the reported mismatch.
sudo apt-get --no-remove install -y libegl-mesa0 libgbm1

STEP="installing Playwright Firefox and its Ubuntu system libraries"
# Playwright 1.62.0 installs its matched Firefox build and required OS libraries.
if ! "$PY" -m playwright install --with-deps firefox; then
  echo >&2
  echo "APT package versions for the conflicting Mesa libraries:" >&2
  apt-cache policy libegl-mesa0 libgbm1 >&2 || true
  echo "If these versions come from different Ubuntu repositories or releases, repair the APT sources/package state, then rerun this script." >&2
  false
fi

STEP="checking Python packages, Chroma, and Playwright"
"$PY" - <<'PY'
import tempfile
from importlib.metadata import version
import chromadb, yaml, ollama, requests, pandas, openpyxl
from sentence_transformers import SentenceTransformer
from playwright.sync_api import sync_playwright
print("Python packages imported; Chroma:", chromadb.__version__)
with tempfile.TemporaryDirectory(prefix="xsstreme_chroma_check_") as directory:
    client = chromadb.PersistentClient(path=directory)
    client.create_collection("dependency_check", embedding_function=None)
with sync_playwright() as playwright:
    browser = playwright.firefox.launch(headless=True)
    page = browser.new_page()
    page.set_content("<title>XSStreme setup</title>")
    assert page.title() == "XSStreme setup"
    print(f"Playwright {version('playwright')} with Firefox {browser.version}")
    browser.close()
print("Chroma PersistentClient and Playwright Firefox check passed.")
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
