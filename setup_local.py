"""Prepare a local Django checkout."""
import argparse
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIVE = ROOT / "db.sqlite3"


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    os.chdir(ROOT)
    if LIVE.exists():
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
