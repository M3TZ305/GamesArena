# GamesArena

GameArena lets players discover games, build teams and enter tournaments. Organizers review rosters and control registration.

[Competition setup, permissions, user stories and data model](docs/competition.md)

## Local setup

Tested on Windows with Python 3.14. Run these commands from the repository root.
If a local database already exists, stop the server first. The restore command backs
up that database before loading the shared copy. Keep your own .env private.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe setup_local.py --restore
.venv\Scripts\python.exe manage.py runserver
```

On later runs use just the last command. Running `setup_local.py` without options
keeps an existing database and applies migrations. New installations get a unique
local secret and console email. Verification codes appear in the server terminal.
For SMTP, set your own credentials in .env. Existing .env files are preserved.

The shared copy includes the season roster, events, results and role assignments.
Sessions and verification codes are removed. Only fictional season accounts retain
their demo logins. Set a local password for an existing administrator with
`python manage.py changepassword USERNAME` in the activated environment.

## Sharing a new season snapshot

Agree on a single editor. After migrations run `python setup_local.py --share`.
Review the data before committing shared/db.sqlite3 and the season covers.
The shared copy still contains account information. Keep it in a private repository.
Personal uploads, live db.sqlite3, backups and .env stay local. After a pull,
use `python setup_local.py --restore` to replace the local copy with the shared one.
SQLite snapshots replace data and cannot merge independent edits.
