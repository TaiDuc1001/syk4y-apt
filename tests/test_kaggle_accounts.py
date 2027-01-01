import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SYK4Y_BIN = str(REPO_ROOT / "syk4y")


def _base_env(tmp_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["HOME"] = str(tmp_path)
    env.pop("KAGGLE_USERNAME", None)
    env.pop("KAGGLE_KEY", None)
    env.pop("KAGGLE_CONFIG_DIR", None)
    env.pop("SYK4Y_ACCOUNT", None)
    env.pop("SYK4Y_ACCOUNTS_FILE", None)
    return env


def _run(args: list[str], env: dict[str, str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [SYK4Y_BIN, *args],
        env=env,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_account_add_list_use_current_and_sync(tmp_path: Path):
    env = _base_env(tmp_path)

    r1 = _run(
        ["kaggle", "account", "add", "--id", "acc1", "--username", "user_one", "--key", "key_one", "--no-validate"],
        env=env,
    )
    assert r1.returncode == 0, r1.stderr

    r2 = _run(
        ["kaggle", "account", "add", "--id", "acc2", "--username", "user_two", "--key", "key_two", "--no-validate"],
        env=env,
    )
    assert r2.returncode == 0, r2.stderr

    r_cur = _run(["kaggle", "account", "current", "--json"], env=env)
    assert r_cur.returncode == 0, r_cur.stderr
    cur = json.loads(r_cur.stdout)
    assert cur["id"] == "acc1"
    assert cur["username"] == "user_one"
    assert cur["source"] == "active:acc1"

    r_use = _run(["kaggle", "account", "use", "acc2"], env=env)
    assert r_use.returncode == 0, r_use.stderr

    kaggle_json = tmp_path / ".kaggle" / "kaggle.json"
    assert kaggle_json.is_file()
    synced = json.loads(kaggle_json.read_text(encoding="utf-8"))
    assert synced == {"username": "user_two", "key": "key_two"}

    r_list = _run(["kaggle", "account", "list"], env=env)
    assert r_list.returncode == 0, r_list.stderr
    assert "* acc2" in r_list.stdout
    assert "  acc1" in r_list.stdout


def test_account_import_and_remove_active(tmp_path: Path):
    env = _base_env(tmp_path)
    kaggle_dir = tmp_path / ".kaggle"
    kaggle_dir.mkdir(parents=True, exist_ok=True)
    (kaggle_dir / "kaggle.json").write_text(
        json.dumps({"username": "legacy_user", "key": "legacy_key"}),
        encoding="utf-8",
    )

    r_imp = _run(["kaggle", "account", "import", "--id", "main", "--no-validate"], env=env)
    assert r_imp.returncode == 0, r_imp.stderr

    r_cur = _run(["kaggle", "account", "current", "--json"], env=env)
    assert r_cur.returncode == 0, r_cur.stderr
    cur = json.loads(r_cur.stdout)
    assert cur["id"] == "main"
    assert cur["username"] == "legacy_user"

    r_rm = _run(["kaggle", "account", "remove", "main"], env=env)
    assert r_rm.returncode == 0, r_rm.stderr

    r_cur2 = _run(["kaggle", "account", "current", "--json"], env=env)
    assert r_cur2.returncode == 0, r_cur2.stderr
    cur2 = json.loads(r_cur2.stdout)
    assert cur2["id"] is None
    assert cur2["username"] == "legacy_user"
    assert cur2["source"].startswith("file:")


def test_resolution_priority_and_invalid_account(tmp_path: Path):
    env = _base_env(tmp_path)
    _run(
        ["kaggle", "account", "add", "--id", "acc1", "--username", "user_one", "--key", "key_one", "--no-validate"],
        env=env,
    )
    _run(
        ["kaggle", "account", "add", "--id", "acc2", "--username", "user_two", "--key", "key_two", "--no-validate"],
        env=env,
    )

    env_with_vars = {**env, "KAGGLE_USERNAME": "env_user", "KAGGLE_KEY": "env_key"}
    r_env = _run(["kaggle", "account", "current", "--json"], env=env_with_vars)
    assert json.loads(r_env.stdout)["username"] == "env_user"

    r_explicit = _run(["kaggle", "account", "current", "--account", "acc2", "--json"], env=env_with_vars)
    assert r_explicit.returncode == 0, r_explicit.stderr
    assert json.loads(r_explicit.stdout)["username"] == "user_two"

    r_bad = _run(["kaggle", "account", "current", "--account", "missing_acc"], env=env)
    assert r_bad.returncode != 0


def test_init_and_doctor_with_multi_account(tmp_path: Path):
    env = _base_env(tmp_path)
    _run(
        ["kaggle", "account", "add", "--id", "acc1", "--username", "user_one", "--key", "key_one", "--no-validate"],
        env=env,
    )
    _run(
        ["kaggle", "account", "add", "--id", "acc2", "--username", "user_two", "--key", "key_two", "--no-validate"],
        env=env,
    )

    proj = tmp_path / "demo_proj"
    (proj / "data").mkdir(parents=True)
    (proj / "data" / "sample.txt").write_text("hello", encoding="utf-8")

    r_init = _run(["--repo-root", str(proj), "init", "--account", "acc2", "data"], env=env)
    assert r_init.returncode == 0, r_init.stderr
    meta = json.loads((proj / "kaggle_upload" / "demo-proj-data" / "dataset-metadata.json").read_text(encoding="utf-8"))
    assert meta["id"] == "user_two/demo-proj-data"

    r_doc = _run(["--repo-root", str(proj), "doctor", "--json"], env=env)
    assert r_doc.returncode == 0, r_doc.stderr
    doc = json.loads(r_doc.stdout)
    assert doc["authentication"]["configured"] is True
    assert doc["authentication"]["account_id"] == "acc1"
    assert doc["authentication"]["username"] == "user_one"
    assert doc["authentication"]["accounts_total"] == 2
    assert doc["authentication"]["accounts_enabled"] == 2


def test_login_registers_account_in_pool(tmp_path: Path):
    env = _base_env(tmp_path)
    r = _run(
        ["kaggle", "login", "--id", "work", "--username", "work_user", "--key", "work_key", "--non-interactive"],
        env=env,
    )
    assert r.returncode == 0, r.stderr

    r_cur = _run(["kaggle", "account", "current", "--json"], env=env)
    assert r_cur.returncode == 0, r_cur.stderr
    cur = json.loads(r_cur.stdout)
    assert cur["id"] == "work"
    assert cur["username"] == "work_user"
