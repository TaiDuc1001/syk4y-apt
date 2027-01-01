# Runtime and prerequisite helpers for `syk4y kaggle upload`.

# shellcheck source=/dev/null
source "${SCRIPT_DIR:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)}/syk4y-cli-lib/python_env.sh"

resolve_wheelhouse_python() {
  local wheel_py="${WHEELHOUSE_PYTHON:-}"
  local detected=""
  if [[ -z "$wheel_py" ]]; then
    detected="$(syk4y_find_repo_venv_python "$REPO_ROOT" || true)"
    if [[ -n "$detected" ]]; then
      wheel_py="$detected"
    else
      wheel_py="$PYTHON_BIN"
    fi
  fi

  if ! syk4y_is_python_bin_usable "$wheel_py"; then
    echo "Wheelhouse Python interpreter is not usable: $wheel_py" >&2
    syk4y_print_python_install_hint
    exit 1
  fi
  printf '%s\n' "$wheel_py"
}

has_uv_pip_for_python() {
  local py="$1"
  if ! command -v uv >/dev/null 2>&1; then
    return 1
  fi
  uv pip list --python "$py" >/dev/null 2>&1
}

ensure_pip() {
  local py="$1"
  if "$py" -m pip --version >/dev/null 2>&1; then
    return 0
  fi

  if has_uv_pip_for_python "$py"; then
    echo "pip module is missing in $py. Trying bootstrap via uv pip ..."
    if uv pip install --python "$py" pip >/dev/null 2>&1; then
      if "$py" -m pip --version >/dev/null 2>&1; then
        return 0
      fi
    fi
  fi

  echo "pip is missing in $py. Trying ensurepip ..."
  if "$py" -m ensurepip --upgrade >/dev/null 2>&1; then
    if "$py" -m pip --version >/dev/null 2>&1; then
      return 0
    fi
  fi

  echo "Error: pip is unavailable in '$py'." >&2
  if command -v uv >/dev/null 2>&1; then
    echo "Try: uv pip install --python \"$py\" pip" >&2
  fi
  echo "Or recreate a local environment: uv venv \"$REPO_ROOT/.venv\"" >&2
  echo "Last resort (system-wide): sudo apt update && sudo apt install -y python3-pip python3-venv" >&2
  exit 1
}

resolve_kaggle_cmd() {
  if [[ -n "${KAGGLE_BIN:-}" && -x "${KAGGLE_BIN}" ]]; then
    KAGGLE_CMD=("$KAGGLE_BIN")
    return 0
  fi

  local python_path="$PYTHON_BIN"
  local python_kaggle=""

  if [[ "$python_path" != */* ]]; then
    python_path="$(command -v "$python_path" 2>/dev/null || true)"
  fi
  if [[ -n "$python_path" ]]; then
    python_kaggle="$(dirname "$python_path")/kaggle"
  fi

  # The Kaggle package installs a console-script entry point but does not
  # provide kaggle.__main__, so `python -m kaggle` is not a valid probe.
  if [[ -n "$python_kaggle" && -x "$python_kaggle" ]]; then
    # Verify if shebang interpreter is broken (relocated environment)
    local shebang=""
    read -r shebang < "$python_kaggle" || true
    if [[ "$shebang" == "#!"* ]]; then
      local interpreter="${shebang#\#!}"
      interpreter="${interpreter%% *}"
      if [[ ! -x "$interpreter" ]]; then
        # Shebang interpreter is missing/broken. Fall back to Python import if usable
        if "$PYTHON_BIN" -c "import sys, kaggle; sys.exit(0)" >/dev/null 2>&1; then
          KAGGLE_CMD=("$PYTHON_BIN" "-c" "from kaggle.cli import main; import sys; sys.exit(main())")
          return 0
        fi
      fi
    fi
    KAGGLE_CMD=("$python_kaggle")
    return 0
  fi
  if command -v kaggle >/dev/null 2>&1; then
    KAGGLE_CMD=(kaggle)
    return 0
  fi

  # Check if python module can run kaggle CLI even if standalone executable is missing
  if "$PYTHON_BIN" -c "import sys, kaggle; from kaggle.cli import main; sys.exit(0)" >/dev/null 2>&1; then
    KAGGLE_CMD=("$PYTHON_BIN" "-c" "from kaggle.cli import main; import sys; sys.exit(main())")
    return 0
  fi
  return 1
}

ensure_kaggle_cli() {
  if resolve_kaggle_cmd; then
    return 0
  fi

  echo "Error: Kaggle CLI is not available in the current environment ($PYTHON_BIN)." >&2
  echo "To install Kaggle CLI in your active environment, run:" >&2
  if [[ -n "${CONDA_PREFIX:-}" ]]; then
    echo "  conda install -c conda-forge kaggle" >&2
    echo "  # or: pip install kaggle" >&2
  elif command -v uv >/dev/null 2>&1; then
    echo "  uv pip install --python \"$PYTHON_BIN\" kaggle" >&2
  else
    echo "  \"$PYTHON_BIN\" -m pip install kaggle" >&2
  fi
  exit 1
}

has_kaggle_credentials() {
  syk4y_has_kaggle_credentials "$PYTHON_BIN" "${KAGGLE_ACCOUNT:-}"
}

ensure_kaggle_upload_prereqs() {
  syk4y_export_kaggle_credentials "$PYTHON_BIN" "${KAGGLE_ACCOUNT:-}"
  ensure_kaggle_cli
  if has_kaggle_credentials; then
    return
  fi
  echo "Error: Kaggle credentials are not configured. Upload requires authentication." >&2
  echo "Run: syk4y kaggle login  (or: syk4y kaggle account add --id main ...)" >&2
  echo "Or set env vars: KAGGLE_USERNAME and KAGGLE_KEY" >&2
  exit 1
}
