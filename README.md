# GamesArena

GameArena helps esports captains and organizers run tournaments from registration to the podium without losing lineups, scores or disputes in group chats.

## Submission documents

- [Features & User Stories](docs/features-and-user-stories.md) — roles, acceptance criteria and demonstration sequence
- [Wireframes](docs/wireframes.md) — page layouts, dialogs and route index
- [UML class diagrams](docs/uml.md) — models, field types, relationships and multiplicities

## Completed features

- Register, verify an email, manage profiles and choose a persistent light or dark theme.
- Discover and compare games, players and teams. Save favorites and manage game-specific player listings.
- Recruit teammates, issue invitations, manage availability and propose friendly matches.
- Create, inspect, edit and delete private tournament drafts. Publish events, review registrations, check lineups and manage a knockout bracket.
- Confirm or dispute scores, review protected evidence, award placements and browse rankings.
- Use personalized notifications and separate player, captain, organizer, moderator and administrator workspaces.
- Review reports, resolve disputes and monitor delayed events. Staff can search tournaments and manage featured events in Django Admin.

## Team

| Contributor | Main work | Request to trace |
|---|---|---|
| معتز المطيري (M3TZ) | Games, teams, tournament lifecycle, profile integration, dashboard and interface refinements | [Tournament routes](apps/tournaments/urls.py) → [views](apps/tournaments/views.py) → [entry rules](apps/tournaments/services.py) → [bracket](apps/tournaments/competition.py) |
| محمد معجب سماح المطيري | Accounts and verification, platform administration, moderation, notifications, home and leaderboard | [Account routes](apps/accounts/urls.py) → [registration](apps/accounts/registration_views.py) → [verification](apps/accounts/otp_services.py) → [profiles](apps/accounts/models.py) |

Both contributors worked across modules. The database records each submitted lineup separately from current team membership. A roster change therefore does not rewrite historical results.

## Fresh checkout

Use Python 3.14 and PowerShell from the repository root. Install the pinned dependencies in a dedicated virtual environment.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe setup_local.py
.venv\Scripts\python.exe manage.py createsuperuser
```

The setup script creates a private `.env` with a random key if missing, runs `migrate --noinput`, configures groups and dashboard permissions for a new database, and runs `check`. It keeps an existing database. For later schema updates run `python manage.py migrate` in the activated environment. Repeat setup preserves existing role assignments. To deliberately reapply default permissions, run `python manage.py setup_groups` and `python manage.py setup_dashboard`.

### Demo data

On a new local SQLite database, run these in order. The season commands require development mode. For a catalog without fictional accounts, run only `seed_arena` instead.

```powershell
.venv\Scripts\python.exe manage.py seed_community
.venv\Scripts\python.exe manage.py seed_player_profiles
.venv\Scripts\python.exe manage.py seed_season
.venv\Scripts\python.exe manage.py seed_staff
.venv\Scripts\python.exe manage.py runserver
```

Open [GameArena](http://127.0.0.1:8000/). The seeded community has eight games, 32 teams and 136 fictional player profiles. Event dates depend on the run date. Use a fresh database to reproduce this setup. A new installation does not copy a developer's accounts, personal uploads, reports or sessions.

On local DEBUG SQLite, `seed_staff` creates ten organizers and five moderators, then distributes seeded captain-owned events. New login details are written once to an ignored `private_uploads/staff-*.csv` file. Keep it private. Repeating the command preserves passwords and manual assignments.

### Demo accounts and permissions

1. Create two player accounts at [registration](http://127.0.0.1:8000/accounts/register/). With the sample console backend, retrieve each verification code from the local server terminal. Never commit a password or SMTP key.
2. Sign in to [Django Admin](http://127.0.0.1:8000/admin/) with the superuser. In **Users**, select one verified account and add **Organizers**. Create another player and add **Moderator** for case review. Save each change. Ordinary organizers and moderators do not need staff or superuser flags.
3. Open [the dashboard](http://127.0.0.1:8000/dashboard/) in separate browser profiles. Use the workspace selector for accounts with several roles. The **Administrator** group controls dashboard operations. Django Admin additionally requires staff access and appropriate model permissions.
4. To demonstrate a staff task, open [Tournaments](http://127.0.0.1:8000/admin/tournaments/tournament/), filter by game, search by event title, change Featured and save. Restore the previous value after the demo.
5. To sign in as one seeded captain, run `python manage.py changepassword g-rakan` in the activated virtual environment. Choose a local password. Use the player workspace to submit a report, then review it from the moderator workspace.

[Competition walkthrough](docs/competition.md) · [Alternate community setup](docs/community.md)

## Verification

```powershell
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.venv\Scripts\python.exe manage.py migrate --check
.venv\Scripts\python.exe manage.py test apps
.venv\Scripts\python.exe -m pip check
```

## Known limitations and handoff

- Fees and team prizes are informational. No payments or transfers are processed.
- The local demo uses SQLite. Production concurrency and external mail delivery require separate testing.
- Publisher art, preset avatars, team crests and home videos ship in each app's static directory. Season profiles reference game art directly. Shared styles, scripts, branding and vendor files live in the project static directory. User uploads use the configured media storage. Keep R2 credentials in the local environment.
- In production, deny direct access to `media/results/` at the web server. The application serves evidence through an authenticated endpoint. Use private storage for confidential uploads.
- Keep the environment, virtual environment, media and local SQLite snapshots out of the submission.
