"""Local development PostgreSQL without administrator rights.

Uses PostgreSQL binaries from (in order): ``--bin-dir``, ``FWC_PG_BIN``, the ``pgserver``
Python wheel installed in the backend virtual environment, or ``PATH``.

Data lives in ``.local/postgres`` (git-ignored). The generated password for the
``fixwithclicks`` role is stored in ``.local/postgres/role-password.txt`` and never
printed except inside the DATABASE_URL that you copy into ``backend/.env``.

Usage::

    python scripts/dev_postgres.py init     # create cluster, role and databases
    python scripts/dev_postgres.py start
    python scripts/dev_postgres.py stop
    python scripts/dev_postgres.py status
    python scripts/dev_postgres.py url      # print the DATABASE_URL lines
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".local" / "postgres"
DATA = STATE / "data"
LOG = STATE / "server.log"
SUPER_PW = STATE / "superuser-password.txt"
ROLE_PW = STATE / "role-password.txt"
PORT = int(os.environ.get("FWC_PG_PORT", "55432"))
ROLE = "fixwithclicks"
DATABASES = ("fixwithclicks", "fixwithclicks_test")


def find_bin(explicit: str | None) -> Path:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    if os.environ.get("FWC_PG_BIN"):
        candidates.append(Path(os.environ["FWC_PG_BIN"]))
    try:
        import pgserver  # type: ignore[import-not-found]

        candidates.append(Path(pgserver.__file__).parent / "pginstall" / "bin")
    except ImportError:
        pass
    for c in candidates:
        if (c / ("pg_ctl.exe" if os.name == "nt" else "pg_ctl")).exists():
            return c
    found = shutil.which("pg_ctl")
    if found:
        return Path(found).parent
    sys.exit("PostgreSQL binaries not found. Install the backend dev dependencies "
             "(pip install pgserver) or pass --bin-dir.")


def run(
    binary: Path, *args: str, env: dict[str, str] | None = None, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(binary), *args], check=check, text=True, capture_output=True,
                          env={**os.environ, **(env or {})})


def psql(bin_dir: Path, sql: str, db: str = "postgres") -> None:
    env = {"PGPASSWORD": SUPER_PW.read_text().strip()}
    result = run(bin_dir / "psql", "-h", "127.0.0.1", "-p", str(PORT), "-U", "postgres", "-d", db,
                 "-v", "ON_ERROR_STOP=1", "-c", sql, env=env, check=False)
    if result.returncode != 0:
        # Never echo the command line: it can contain the generated role password.
        sys.exit(f"psql failed: {result.stderr.strip()}")


def is_running(bin_dir: Path) -> bool:
    return run(bin_dir / "pg_ctl", "-D", str(DATA), "status", check=False).returncode == 0


def start(bin_dir: Path) -> None:
    if is_running(bin_dir):
        print(f"PostgreSQL already running on 127.0.0.1:{PORT}")
        return
    # Do not capture output: the server process inherits the handles and would keep the
    # pipe open forever (Windows), blocking this script. On Windows the server is also
    # detached from this console; otherwise its backends fail (0xC0000142) once the
    # terminal that started it closes.
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.run(
        [str(bin_dir / "pg_ctl"), "-D", str(DATA), "-l", str(LOG), "-w", "-t", "60",
         "-o", f"-p {PORT} -c listen_addresses=127.0.0.1", "start"],
        check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=flags,
    )
    print(f"PostgreSQL started on 127.0.0.1:{PORT}")


def init(bin_dir: Path) -> None:
    if DATA.exists():
        print("Cluster already initialised.")
    else:
        STATE.mkdir(parents=True, exist_ok=True)
        SUPER_PW.write_text(secrets.token_urlsafe(24))
        ROLE_PW.write_text(secrets.token_urlsafe(24))
        with tempfile.NamedTemporaryFile("w", delete=False, suffix=".pw") as pw:
            pw.write(SUPER_PW.read_text())
        try:
            run(bin_dir / "initdb", "-D", str(DATA), "-U", "postgres", "-E", "UTF8",
                "--auth=scram-sha-256", f"--pwfile={pw.name}", "--locale=C")
        finally:
            os.unlink(pw.name)
        print("Cluster initialised.")
    start(bin_dir)
    time.sleep(1)
    role_pw = ROLE_PW.read_text().strip()
    psql(bin_dir, f"DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='{ROLE}') THEN "
                  f"CREATE ROLE {ROLE} LOGIN PASSWORD '{role_pw}'; END IF; END $$;")
    for db in DATABASES:
        env = {"PGPASSWORD": SUPER_PW.read_text().strip()}
        exists = run(bin_dir / "psql", "-h", "127.0.0.1", "-p", str(PORT), "-U", "postgres", "-tAc",
                     f"SELECT 1 FROM pg_database WHERE datname='{db}'", env=env).stdout.strip()
        if not exists:
            psql(bin_dir, f"CREATE DATABASE {db} OWNER {ROLE}")
    print("Role and databases ready. Run 'url' to print the connection settings.")


def url() -> None:
    role_pw = ROLE_PW.read_text().strip()
    print(f"FWC_DATABASE_URL=postgresql+asyncpg://{ROLE}:{role_pw}@127.0.0.1:{PORT}/{DATABASES[0]}")
    print(f"FWC_TEST_DATABASE_URL=postgresql+asyncpg://{ROLE}:{role_pw}@127.0.0.1:{PORT}/{DATABASES[1]}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["init", "start", "stop", "status", "url"])
    parser.add_argument("--bin-dir")
    args = parser.parse_args()
    if args.command == "url":
        url()
        return
    bin_dir = find_bin(args.bin_dir)
    if args.command == "init":
        init(bin_dir)
    elif args.command == "start":
        start(bin_dir)
    elif args.command == "stop":
        if is_running(bin_dir):
            run(bin_dir / "pg_ctl", "-D", str(DATA), "-w", "stop")
        print("PostgreSQL stopped")
    else:
        print("running" if is_running(bin_dir) else "stopped")


if __name__ == "__main__":
    main()
