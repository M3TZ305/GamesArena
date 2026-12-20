"""Prepare a local Django checkout or refresh the shared SQLite snapshot."""
import argparse
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIVE = ROOT / "db.sqlite3"
SHARED = ROOT / "shared" / "db.sqlite3"


def copy_database(source, target, *, share=False):
    target.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        tmp = Path(folder) / "copy.sqlite3"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src, closing(sqlite3.connect(tmp)) as dst:
            src.backup(dst)
            if share:
                dst.execute("PRAGMA secure_delete=ON")
                dst.execute("DELETE FROM django_session")
                dst.execute("""UPDATE accounts_emailverification SET code_hash='', nonce='',
                               expires_at=NULL, last_sent_at=NULL, attempts=0, send_history='[]'""")
                # Keep logins only for reserved fictional players.
                dst.execute("""UPDATE accounts_user SET password='!' WHERE is_staff OR is_superuser
                               OR email NOT LIKE '%@example.invalid'
                               OR NOT EXISTS (SELECT 1 FROM teams_playercard p
                                              WHERE p.user_id=accounts_user.id AND p.demo_index BETWEEN 1 AND 136)""")
                dst.commit()
                dst.execute("VACUUM")
            if dst.execute("PRAGMA integrity_check").fetchone() != ("ok",) or dst.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("SQLite integrity check failed")
        os.replace(tmp, target)


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--share", action="store_true", help="Refresh the shared snapshot from local data")
    modes.add_argument("--restore", action="store_true", help="Back up and replace an existing local DB")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.share:
        copy_database(LIVE, SHARED, share=True)
        print("Updated shared/db.sqlite3")
        return

    if args.restore:
        if not SHARED.is_file():
            raise SystemExit("Missing shared/db.sqlite3")
        if LIVE.exists():
            if any(Path(str(LIVE) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
                raise SystemExit("Close SQLite connections and retry.")
            backup = ROOT / datetime.now().strftime("backup-%Y%m%d-%H%M%S-%f.sqlite3")
            copy_database(LIVE, backup)
            print("Local backup:", backup.name)
        copy_database(SHARED, LIVE)
    elif LIVE.exists():
        print("Keeping existing local database.")

    env = ROOT / ".env"
    if not env.exists():
        with env.open("x", encoding="utf8") as file:
            file.write("SECRET_KEY=" + secrets.token_urlsafe(48) + "\n")
            file.write((ROOT / ".env.example").read_text(encoding="utf8"))
    # Re-running setup must not restore permissions deliberately removed by staff.
    actions = [["migrate", "--noinput"]]
    if not LIVE.exists() or LIVE.stat().st_size == 0:
        actions.extend([["setup_groups"], ["setup_dashboard"]])
    actions.append(["check"])
    for action in actions:
        subprocess.run([sys.executable, "manage.py", *action], check=True)


if __name__ == "__main__":
    main()
