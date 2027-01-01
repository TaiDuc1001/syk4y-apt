# Argument parsing and context initialization for `syk4y kaggle upload`.

# shellcheck source=/dev/null
source "${SCRIPT_DIR:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)}/syk4y-cli-lib/project_root.sh"

kaggle_upload_usage() {
  cat "$SCRIPT_DIR/templates/kaggle-upload-usage.txt"
}

kaggle_upload_parse_args() {
  REPO_ROOT_OVERRIDE=""
  UPLOAD_ROOT_OVERRIDE=""
  VERSION_MESSAGE_OVERRIDE=""
  DIR_MODE_OVERRIDE=""
  FORCE_UPLOAD_OVERRIDE=0
  DRY_RUN_OVERRIDE=0
  BUILD_WHEEL_ONLY=0
  WHEEL_ARCH_OVERRIDE=""
  EXCLUDE_PATTERNS=()
  REPORT_PATH=""
  ACCOUNT_OVERRIDE=""
  ARTIFACT_FILTERS=()
  ARTIFACT_FILTER_IDS=()

  while [[ $# -gt 0 ]]; do
    case "$1" in
      -u|--upload-dir)
        if [[ $# -lt 2 ]]; then
          echo "Missing value for $1" >&2
          exit 2
        fi
        UPLOAD_ROOT_OVERRIDE="$2"
        shift 2
        ;;
      --force)
        FORCE_UPLOAD_OVERRIDE=1
        shift
        ;;
      --dry-run)
        DRY_RUN_OVERRIDE=1
        shift
        ;;
      -m|--message)
        if [[ $# -lt 2 ]]; then
          echo "Missing value for $1" >&2
          exit 2
        fi
        VERSION_MESSAGE_OVERRIDE="$2"
        shift 2
        ;;
      --dir-mode)
        if [[ $# -lt 2 ]]; then
          echo "Missing value for $1" >&2
          exit 2
        fi
        DIR_MODE_OVERRIDE="$2"
        shift 2
        ;;
      --repo-root)
        if [[ $# -lt 2 ]]; then
          echo "Missing value for $1" >&2
          exit 2
        fi
        REPO_ROOT_OVERRIDE="$2"
        shift 2
        ;;
      --build-wheel-only)
        BUILD_WHEEL_ONLY=1
        shift
        ;;
      --arch)
        if [[ $# -lt 2 ]]; then
          echo "Missing value for $1" >&2
          exit 2
        fi
        WHEEL_ARCH_OVERRIDE="$2"
        shift 2
        ;;
      --wheel-arch)
        if [[ $# -lt 2 ]]; then
          echo "Missing value for $1" >&2
          exit 2
        fi
        echo "Warning: --wheel-arch is deprecated and will be removed in a future version. Use --arch instead." >&2
        WHEEL_ARCH_OVERRIDE="$2"
        shift 2
        ;;
      --exclude)
        if [[ $# -lt 2 ]]; then
          echo "Missing value for $1" >&2
          exit 2
        fi
        EXCLUDE_PATTERNS+=("$2")
        shift 2
        ;;
      --exclude=*)
        EXCLUDE_PATTERNS+=("${1#*=}")
        shift
        ;;
      --report)
        if [[ $# -lt 2 ]]; then
          echo "Missing value for $1" >&2
          exit 2
        fi
        REPORT_PATH="$2"
        shift 2
        ;;
      --report=*)
        REPORT_PATH="${1#*=}"
        shift
        ;;
      --account)
        if [[ $# -lt 2 ]]; then
          echo "Missing value for $1" >&2
          exit 2
        fi
        ACCOUNT_OVERRIDE="$2"
        shift 2
        ;;
      --account=*)
        ACCOUNT_OVERRIDE="${1#*=}"
        shift
        ;;
      -h|--help)
        kaggle_upload_usage
        exit 0
        ;;
      --)
        shift
        while [[ $# -gt 0 ]]; do
          ARTIFACT_FILTERS+=("$1")
          shift
        done
        ;;
      -*)
        echo "Unknown option: $1" >&2
        kaggle_upload_usage >&2
        exit 2
        ;;
      *)
        ARTIFACT_FILTERS+=("$1")
        shift
        ;;
    esac
  done

  if [[ "${#ARTIFACT_FILTERS[@]}" -gt 0 ]]; then
    local artifact artifact_id
    local -A seen_filter_ids=()
    local -A filter_id_owner=()

    for artifact in "${ARTIFACT_FILTERS[@]}"; do
      if [[ -z "$artifact" ]]; then
        echo "Error: artifact name cannot be empty." >&2
        exit 2
      fi

      artifact_id="$(syk4y_slugify "$artifact")"
      if [[ -n "${filter_id_owner[$artifact_id]+x}" ]] && [[ "${filter_id_owner[$artifact_id]}" != "$artifact" ]]; then
        echo "Error: artifact slug collision between '${filter_id_owner[$artifact_id]}' and '$artifact' (slug: '$artifact_id')." >&2
        echo "Use distinct artifact names that slugify uniquely." >&2
        exit 2
      fi

      if [[ -z "${seen_filter_ids[$artifact_id]+x}" ]]; then
        seen_filter_ids["$artifact_id"]=1
        filter_id_owner["$artifact_id"]="$artifact"
        ARTIFACT_FILTER_IDS+=("$artifact_id")
      fi
    done
  fi
}

kaggle_upload_prepare_context() {
  REPO_ROOT="$(syk4y_resolve_project_root "$REPO_ROOT_OVERRIDE" "$(pwd)")"

  REPO_NAME="$(basename "$REPO_ROOT")"
  BASE_DATASET_SLUG="$(syk4y_slugify "$REPO_NAME")"

  UPLOAD_ROOT="$REPO_ROOT/kaggle_upload"
  STATE_FILE="$UPLOAD_ROOT/.upload-state.json"

  ARTIFACT_IDS=()
  ALL_ARTIFACT_IDS=()

  DIR_MODE="zip"
  ARTIFACT_ZIP_MODE="$DIR_MODE"
  VERSION_MESSAGE="Artifacts update $(date '+%Y-%m-%d %H:%M:%S')"
  WHEELHOUSE_DATASET_DIR="$UPLOAD_ROOT/${BASE_DATASET_SLUG}-wheelhouse"
  WHEELHOUSE_PATH="$WHEELHOUSE_DATASET_DIR/wheelhouse.zip"
  WHEEL_JOBS="${WHEEL_JOBS:-16}"
  WHEELHOUSE_ZIP_MODE="${WHEELHOUSE_ZIP_MODE:-store}"
  WHEEL_FAIL_ON_MISSING="${WHEEL_FAIL_ON_MISSING:-0}"
  WHEELHOUSE_INPUT_KEY="__wheelhouse_input__"
  WHEELHOUSE_INPUT_HASH=""
  FORCE_UPLOAD=0
  DRY_RUN="${DRY_RUN_OVERRIDE:-0}"
  WHEEL_ARCH="${WHEEL_ARCH:-native}"
  KAGGLE_ACCOUNT="${ACCOUNT_OVERRIDE:-${SYK4Y_ACCOUNT:-}}"
  if [[ -n "$WHEEL_ARCH_OVERRIDE" ]]; then
    WHEEL_ARCH="$WHEEL_ARCH_OVERRIDE"
  fi

  if [[ -n "$UPLOAD_ROOT_OVERRIDE" ]]; then
    UPLOAD_ROOT="$UPLOAD_ROOT_OVERRIDE"
    STATE_FILE="$UPLOAD_ROOT/.upload-state.json"
  fi
  if [[ "$FORCE_UPLOAD_OVERRIDE" -eq 1 ]]; then
    FORCE_UPLOAD=1
  fi
  if [[ -n "$VERSION_MESSAGE_OVERRIDE" ]]; then
    VERSION_MESSAGE="$VERSION_MESSAGE_OVERRIDE"
  fi
  if [[ -n "$DIR_MODE_OVERRIDE" ]]; then
    DIR_MODE="$DIR_MODE_OVERRIDE"
    ARTIFACT_ZIP_MODE="$DIR_MODE_OVERRIDE"
  fi

  if [[ "$DIR_MODE" == "store" ]]; then
    DIR_MODE="zip"
    ARTIFACT_ZIP_MODE="store"
  fi

  # Recompute derived paths after applying CLI overrides.
  WHEELHOUSE_DATASET_DIR="$UPLOAD_ROOT/${BASE_DATASET_SLUG}-wheelhouse"
  WHEELHOUSE_PATH="$WHEELHOUSE_DATASET_DIR/wheelhouse.zip"

  declare -gA ARTIFACT_SOURCE_SPEC
  declare -gA ARTIFACT_ITEM_NAMES
  KAGGLE_CMD=()
}
