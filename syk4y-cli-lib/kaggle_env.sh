#!/usr/bin/env bash

_SYK4Y_KAGGLE_ENV_ROOT="${SCRIPT_DIR:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)}"

syk4y_read_kaggle_field() {
  local pybin="$1"
  local field="$2"
  local account_id="${3:-${SYK4Y_ACCOUNT:-}}"
  local args=("$_SYK4Y_KAGGLE_ENV_ROOT/syk4y-lib/account_cli.py" resolve --field "$field")
  if [[ -n "$account_id" ]]; then
    args+=(--account "$account_id")
  fi
  "$pybin" "${args[@]}"
}

syk4y_resolve_kaggle_username() {
  local pybin="$1"
  local strict_mode="${2:-0}"
  local account_id="${3:-${SYK4Y_ACCOUNT:-}}"
  local detected=""
  local rc=0

  if [[ -z "$account_id" && -n "${KAGGLE_USERNAME:-}" ]]; then
    printf '%s\n' "$KAGGLE_USERNAME"
    return 0
  fi

  detected="$(syk4y_read_kaggle_field "$pybin" username "$account_id")" || rc=$?
  if [[ "$rc" -eq 2 ]]; then
    exit 1
  fi
  if [[ -n "$detected" ]]; then
    printf '%s\n' "$detected"
    return 0
  fi

  if [[ "$strict_mode" == "1" ]]; then
    echo "Error: could not resolve Kaggle username. Set KAGGLE_USERNAME, run 'syk4y kaggle account use <id>', or configure ~/.kaggle/kaggle.json." >&2
    exit 1
  fi

  echo "Warning: Kaggle username not found. Using placeholder 'your-kaggle-username'." >&2
  echo "Set KAGGLE_USERNAME (or run 'syk4y kaggle login' / 'syk4y kaggle account add') to generate real dataset ids." >&2
  printf '%s\n' "your-kaggle-username"
}

syk4y_has_kaggle_credentials() {
  local pybin="$1"
  local account_id="${2:-${SYK4Y_ACCOUNT:-}}"

  if [[ -z "$account_id" && -n "${KAGGLE_USERNAME:-}" && -n "${KAGGLE_KEY:-}" ]]; then
    return 0
  fi

  local username="" key="" rc=0
  username="$(syk4y_read_kaggle_field "$pybin" username "$account_id")" || rc=$?
  if [[ "$rc" -eq 2 ]]; then
    exit 1
  fi
  key="$(syk4y_read_kaggle_field "$pybin" key "$account_id" || true)"
  [[ -n "$username" && -n "$key" ]]
}

syk4y_export_kaggle_credentials() {
  local pybin="$1"
  local account_id="${2:-${SYK4Y_ACCOUNT:-}}"
  local username="" key="" rc=0

  if [[ -n "$account_id" ]]; then
    username="$(syk4y_read_kaggle_field "$pybin" username "$account_id")" || rc=$?
    if [[ "$rc" -eq 2 ]]; then
      exit 1
    fi
    key="$(syk4y_read_kaggle_field "$pybin" key "$account_id" || true)"
  else
    username="${KAGGLE_USERNAME:-}"
    key="${KAGGLE_KEY:-}"
    if [[ -z "$username" ]]; then
      username="$(syk4y_read_kaggle_field "$pybin" username || true)"
    fi
    if [[ -z "$key" ]]; then
      key="$(syk4y_read_kaggle_field "$pybin" key || true)"
    fi
  fi

  if [[ -n "$username" ]]; then
    export KAGGLE_USERNAME="$username"
  fi
  if [[ -n "$key" ]]; then
    export KAGGLE_KEY="$key"
  fi
}
