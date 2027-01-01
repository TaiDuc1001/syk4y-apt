#!/usr/bin/env python3
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

ACCOUNTS_DIR = Path.home() / ".syk4y"
ACCOUNTS_FILE = ACCOUNTS_DIR / "accounts.json"

_UNSET = object()


def get_accounts_file() -> Path:
    override = os.environ.get("SYK4Y_ACCOUNTS_FILE", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".syk4y" / "accounts.json"


def _load_raw() -> dict:
    path = get_accounts_file()
    if not path.exists():
        return {"active_account": None, "accounts": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"active_account": None, "accounts": []}
        accounts = data.get("accounts", [])
        if not isinstance(accounts, list):
            accounts = []
        active = data.get("active_account")
        if active is not None and not isinstance(active, str):
            active = None
        return {"active_account": active, "accounts": accounts}
    except Exception:
        return {"active_account": None, "accounts": []}


def _save_raw(data: dict) -> None:
    path = get_accounts_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "active_account": data.get("active_account"),
        "accounts": data.get("accounts", []),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def load_accounts() -> list[dict]:
    return _load_raw().get("accounts", [])


def save_accounts(accounts: list[dict], active_account=_UNSET) -> None:
    raw = _load_raw()
    if active_account is _UNSET:
        active_account = raw.get("active_account")
    _save_raw({"active_account": active_account, "accounts": accounts})


def get_active_account_id() -> Optional[str]:
    raw = _load_raw()
    active_id = raw.get("active_account")
    if not active_id:
        return None
    for acc in raw.get("accounts", []):
        if acc.get("id") == active_id:
            return active_id
    return None


def get_active_account() -> Optional[dict]:
    active_id = get_active_account_id()
    if not active_id:
        return None
    return get_account(active_id)


def get_account(account_id: str) -> Optional[dict]:
    for acc in load_accounts():
        if acc.get("id") == account_id:
            return acc
    return None


def sync_kaggle_json(
    username: str,
    key: str,
    kaggle_json_path: Optional[Path] = None,
) -> Path:
    if kaggle_json_path is None:
        config_dir = os.environ.get("KAGGLE_CONFIG_DIR", "").strip()
        if config_dir:
            kaggle_json_path = Path(config_dir).expanduser() / "kaggle.json"
        else:
            kaggle_json_path = Path.home() / ".kaggle" / "kaggle.json"
    kaggle_json_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        kaggle_json_path.parent.chmod(0o700)
    except OSError:
        pass
    kaggle_json_path.write_text(
        json.dumps({"username": username, "key": key}, indent=2) + "\n",
        encoding="utf-8",
    )
    try:
        kaggle_json_path.chmod(0o600)
    except OSError:
        pass
    return kaggle_json_path


def set_active_account(account_id: str, sync_kaggle: bool = True) -> dict:
    raw = _load_raw()
    accounts = raw.get("accounts", [])
    target = None
    for acc in accounts:
        if acc.get("id") == account_id:
            target = acc
            break
    if target is None:
        raise ValueError(f"Account '{account_id}' not found.")
    _save_raw({"active_account": account_id, "accounts": accounts})
    if sync_kaggle:
        sync_kaggle_json(target["username"], target["key"])
    return target


def add_account(
    account_id: str,
    username: str,
    key: str,
    max_concurrent_gpu: int = 2,
    weekly_gpu_limit_hours: int = 30,
    enabled: bool = True,
    force: bool = False,
    set_active: bool = False,
    sync_kaggle: bool = False,
) -> dict:
    raw = _load_raw()
    accounts = raw.get("accounts", [])
    active_id = raw.get("active_account")

    entry = {
        "id": account_id,
        "username": username,
        "key": key,
        "max_concurrent_gpu": max_concurrent_gpu,
        "weekly_gpu_limit_hours": weekly_gpu_limit_hours,
        "enabled": enabled,
    }

    existing_idx = None
    for idx, acc in enumerate(accounts):
        if acc.get("id") == account_id:
            existing_idx = idx
            break

    if existing_idx is not None:
        if not force:
            raise ValueError(
                f"Account '{account_id}' already exists. Use --force to overwrite."
            )
        accounts[existing_idx] = entry
    else:
        accounts.append(entry)

    should_activate = set_active or (not active_id and len(accounts) == 1)
    if should_activate:
        active_id = account_id

    _save_raw({"active_account": active_id, "accounts": accounts})

    if sync_kaggle and active_id == account_id:
        sync_kaggle_json(username, key)

    return entry


def update_account(account_id: str, sync_kaggle: bool = False, **kwargs) -> dict:
    raw = _load_raw()
    accounts = raw.get("accounts", [])
    active_id = raw.get("active_account")
    for i, acc in enumerate(accounts):
        if acc.get("id") == account_id:
            acc.update(kwargs)
            accounts[i] = acc
            _save_raw({"active_account": active_id, "accounts": accounts})
            if sync_kaggle and active_id == account_id:
                sync_kaggle_json(acc["username"], acc["key"])
            return acc
    raise ValueError(f"Account '{account_id}' not found.")


def remove_account(account_id: str) -> None:
    raw = _load_raw()
    accounts = raw.get("accounts", [])
    active_id = raw.get("active_account")
    new_accounts = [a for a in accounts if a.get("id") != account_id]
    if len(new_accounts) == len(accounts):
        raise ValueError(f"Account '{account_id}' not found.")
    if active_id == account_id:
        active_id = None
    _save_raw({"active_account": active_id, "accounts": new_accounts})


def _wsl_windows_path(value: str) -> Optional[Path]:
    if not value or len(value) < 3 or value[1:3] != ":\\":
        return None
    drive = value[0].lower()
    rest = value[3:].replace("\\", "/")
    return Path("/mnt") / drive / rest


def _is_wsl() -> bool:
    if os.environ.get("WSL_DISTRO_NAME"):
        return True
    try:
        return "microsoft" in Path("/proc/version").read_text(
            encoding="utf-8", errors="ignore"
        ).lower()
    except Exception:
        return False


def find_kaggle_json_candidates() -> list[Path]:
    seen = set()
    result = []

    def add(path: Optional[Path]) -> None:
        if path is None:
            return
        try:
            resolved = Path(path).expanduser()
        except Exception:
            return
        key = str(resolved)
        if key in seen:
            return
        seen.add(key)
        result.append(resolved)

    config_dir = os.environ.get("KAGGLE_CONFIG_DIR", "").strip()
    if config_dir:
        add(Path(config_dir) / "kaggle.json")

    add(Path.home() / ".kaggle" / "kaggle.json")

    if not _is_wsl():
        return result

    userprofile = _wsl_windows_path(os.environ.get("USERPROFILE", ""))
    if userprofile is not None:
        add(userprofile / ".kaggle" / "kaggle.json")

    parts = Path.cwd().parts
    if len(parts) >= 5 and parts[1] == "mnt" and parts[3] == "Users":
        add(Path("/", *parts[1:5]) / ".kaggle" / "kaggle.json")

    for users_root in sorted(Path("/mnt").glob("[a-zA-Z]/Users")):
        try:
            user_dirs = sorted(users_root.iterdir(), key=lambda p: p.name.lower())
        except Exception:
            continue
        for user_dir in user_dirs:
            add(user_dir / ".kaggle" / "kaggle.json")

    return result


def read_kaggle_json_credentials(path: Optional[Path] = None) -> Optional[dict]:
    candidates = [Path(path).expanduser()] if path is not None else find_kaggle_json_candidates()
    for cfg in candidates:
        if not cfg.is_file():
            continue
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        username = str(data.get("username") or "").strip()
        key = str(data.get("key") or "").strip()
        if username or key:
            return {
                "id": None,
                "username": username,
                "key": key,
                "source": f"file:{cfg}",
                "enabled": True,
            }
    return None


def import_kaggle_json(
    account_id: Optional[str] = None,
    path: Optional[Path] = None,
    force: bool = False,
    set_active: bool = True,
    sync_kaggle: bool = False,
) -> dict:
    creds = read_kaggle_json_credentials(path=path)
    if not creds or not creds.get("username") or not creds.get("key"):
        target = str(path) if path else "~/.kaggle/kaggle.json"
        raise ValueError(f"Valid Kaggle credentials not found at {target}.")
    resolved_id = (account_id or creds["username"]).strip()
    return add_account(
        account_id=resolved_id,
        username=creds["username"],
        key=creds["key"],
        force=force,
        set_active=set_active,
        sync_kaggle=sync_kaggle,
    )


def resolve_credentials(
    account_id: Optional[str] = None,
    strict_account: bool = True,
) -> Optional[dict]:
    target_id = (account_id or "").strip() or os.environ.get("SYK4Y_ACCOUNT", "").strip()
    if target_id:
        acc = get_account(target_id)
        if acc is None:
            if strict_account:
                raise ValueError(
                    f"Kaggle account '{target_id}' not found in {get_accounts_file()}."
                )
            return None
        return {
            "id": acc["id"],
            "username": acc.get("username", ""),
            "key": acc.get("key", ""),
            "source": f"account:{acc['id']}",
            "enabled": acc.get("enabled", True),
        }

    env_user = os.environ.get("KAGGLE_USERNAME", "").strip()
    env_key = os.environ.get("KAGGLE_KEY", "").strip()
    if env_user and env_key:
        return {
            "id": None,
            "username": env_user,
            "key": env_key,
            "source": "env",
            "enabled": True,
        }

    active = get_active_account()
    if active is not None:
        return {
            "id": active["id"],
            "username": env_user or active.get("username", ""),
            "key": env_key or active.get("key", ""),
            "source": f"active:{active['id']}",
            "enabled": active.get("enabled", True),
        }

    file_creds = read_kaggle_json_credentials()
    if file_creds is not None:
        return {
            "id": None,
            "username": env_user or file_creds.get("username", ""),
            "key": env_key or file_creds.get("key", ""),
            "source": file_creds["source"],
            "enabled": True,
        }

    enabled = get_enabled_accounts()
    if enabled:
        first = enabled[0]
        return {
            "id": first["id"],
            "username": env_user or first.get("username", ""),
            "key": env_key or first.get("key", ""),
            "source": f"pool:{first['id']}",
            "enabled": True,
        }

    if env_user or env_key:
        return {
            "id": None,
            "username": env_user,
            "key": env_key,
            "source": "env",
            "enabled": True,
        }

    return None


def _resolve_kaggle_cmd() -> Optional[list[str]]:
    kaggle_bin = os.environ.get("KAGGLE_BIN", "").strip()
    if kaggle_bin and os.access(kaggle_bin, os.X_OK):
        return [kaggle_bin]

    py_kaggle = Path(sys.executable).parent / "kaggle"
    if py_kaggle.is_file() and os.access(py_kaggle, os.X_OK):
        try:
            first_line = py_kaggle.read_text(encoding="utf-8", errors="ignore").splitlines()[0]
            if first_line.startswith("#!"):
                interp = first_line[2:].strip().split()[0]
                if not os.access(interp, os.X_OK):
                    if importlib.util.find_spec("kaggle") is not None:
                        return [
                            sys.executable,
                            "-c",
                            "from kaggle.cli import main; import sys; sys.exit(main())",
                        ]
        except Exception:
            pass
        return [str(py_kaggle)]

    found = shutil.which("kaggle")
    if found:
        return [found]

    if importlib.util.find_spec("kaggle") is not None:
        return [
            sys.executable,
            "-c",
            "from kaggle.cli import main; import sys; sys.exit(main())",
        ]

    return None


def validate_account(acc: dict) -> tuple[bool, str]:
    cmd = _resolve_kaggle_cmd()
    if not cmd:
        return False, "kaggle CLI not found"
    env = {**os.environ, "KAGGLE_USERNAME": acc["username"], "KAGGLE_KEY": acc["key"]}
    try:
        result = subprocess.run(
            [*cmd, "datasets", "list", "-s", "test", "-p", "1"],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0:
            return True, "OK"
        return False, result.stderr.strip() or result.stdout.strip() or "Unknown error"
    except FileNotFoundError:
        return False, "kaggle CLI not found"
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except Exception as e:
        return False, str(e)


def get_enabled_accounts() -> list[dict]:
    return [a for a in load_accounts() if a.get("enabled", True)]
