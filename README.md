# GameArena

GameArena helps esports captains and organizers run tournaments from registration to the podium without losing lineups, scores or disputes in group chats.

## Submission documents

- [Features & User Stories](docs/features-and-user-stories.md) — roles, acceptance criteria and demonstration sequence
- [Wireframes](docs/wireframes.md) — page layouts, dialogs and route index
- [UML class diagrams](docs/uml.md) — models, field types, relationships and multiplicities

The submission includes 46 wireframe sketches and 11 UML diagrams covering 40 application models and 347 fields.

## Completed features

- Register, verify an email, manage profiles and choose a persistent light or dark theme.
- Discover and compare games, players and teams. Save favorites and manage game-specific player listings.
- Recruit teammates, issue invitations, manage availability and propose friendly matches.
- Create, inspect, edit and delete private tournament drafts. Publish events, review registrations, check lineups and manage a knockout bracket.
- Confirm or dispute scores, review protected evidence, award placements and browse rankings.
- Use personalized notifications and separate player, captain, organizer, moderator and administrator workspaces.
- Review reports, resolve disputes and monitor delayed events. Staff can search tournaments and manage featured events in Django Admin.
- Submit private support requests with optional screenshots. Moderators review general tickets and authorized administrators can review all categories.
- Inspect match history, the last five results and game-specific rankings in the player hub and profiles.
- Keep organizers and moderators out of competitive lineups. Recheck eligibility at registration and approval.

## Scoring

| Result | Points |
|---|---:|
| Match win | 10 |
| Match loss | 0 |
| Participation | 5 once per event |
| First / second / third | 100 / 60 / 30 |

Win rate uses matches. Title rate uses completed tournaments. The [ranking service](apps/matches/services/leaderboard.py) breaks ties by titles, wins, fewer participations and then record ID. Weekly and monthly filters cover 7 and 30 days. The [archive](apps/matches/season_archive.py) preserves eligible four-team demo outcomes without inventing scores. Real fixtures supersede the entire archived draw for that event.

## Team

| Contributor | Main work | Request to trace |
|---|---|---|
| معتز المطيري (M3TZ) | Games, teams, tournament lifecycle, profile integration, dashboard and interface refinements | [Tournament routes](apps/tournaments/urls.py) → [views](apps/tournaments/views.py) → [entry rules](apps/tournaments/services.py) → [bracket](apps/tournaments/competition.py) |
| محمد معجب سماح المطيري | Accounts and verification, platform administration, moderation, notifications, home and leaderboard | [Account routes](apps/accounts/urls.py) → [registration](apps/accounts/registration_views.py) → [verification](apps/accounts/otp_services.py) → [profiles](apps/accounts/models.py) |

Both contributors worked across modules. The database records each submitted lineup separately from current team membership. A roster change therefore does not rewrite historical results.

## Fresh checkout

Use Python 3.14 and PowerShell from the repository root. Install the [pinned Python dependencies](requirements.txt) in a dedicated virtual environment. Bootstrap and Bootstrap Icons are [included locally](static/vendor). No Node build is required.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe setup_local.py
.venv\Scripts\python.exe manage.py createsuperuser
```

The setup script creates a private `.env` with a random key if missing, runs `migrate --noinput`, configures groups and dashboard permissions for a new database, and runs `check`. It keeps an existing database. After pulling updates, refresh the dependencies and run `.venv\Scripts\python.exe manage.py migrate` to apply schema and data migrations, including the season archive. Repeat setup preserves existing role assignments. To deliberately reapply default permissions, run `python manage.py setup_groups` and `python manage.py setup_dashboard`.

### Demo data

On a new local SQLite database, run these in order. The season commands require development mode. For a catalog without fictional accounts, run only `seed_arena` instead.

```powershell
.venv\Scripts\python.exe manage.py seed_community
.venv\Scripts\python.exe manage.py seed_player_profiles
.venv\Scripts\python.exe manage.py seed_season
.venv\Scripts\python.exe manage.py seed_staff
.venv\Scripts\python.exe manage.py runserver
```

Open [GameArena](http://127.0.0.1:8000/). The seeded community has eight games, 32 teams and 136 fictional player profiles. A fresh demo also includes 10 organizers and 5 moderators. The verified first run created 112 tournaments and 352 archived outcomes. Dates and counts change as the season advances. Use a fresh database to reproduce this setup. A new installation does not copy a developer's accounts, personal uploads, reports or sessions.

On local DEBUG SQLite, `seed_staff` creates ten organizers and five moderators, then distributes seeded captain-owned events. New login details are written once to an ignored `private_uploads/staff-*.csv` file. Keep it private. Repeating the command preserves passwords and manual assignments.

### Demo accounts and permissions

1. Start at [registration](http://127.0.0.1:8000/accounts/register/) and read the verification code in the development server terminal with the default console email backend. Use separate browser profiles for each role.
2. For the seeded organizer and moderator accounts, use the local sign-in file created by `seed_staff`. These accounts use fictional addresses and do not need Django staff access.
3. Seeded players start with unusable passwords. On a fresh demo with all 136 reserved players, run `.venv\Scripts\python.exe manage.py setup_season_players` and follow the password prompt to enable the accounts and verify their local emails. Keep demo credentials private.
4. Open [the dashboard](http://127.0.0.1:8000/dashboard/) as a player, captain, organizer or moderator. Compare [rankings](http://127.0.0.1:8000/matches/leaderboard/) with the corresponding profile. Submit a [support ticket](http://127.0.0.1:8000/contact/) to test role-specific access.
5. Use the superuser for administration. The separate [Django Admin](http://127.0.0.1:8000/admin/) requires staff access and appropriate model permissions. In [Tournaments](http://127.0.0.1:8000/admin/tournaments/tournament/), search by title, filter by game and toggle Featured.

[Competition walkthrough](docs/competition.md) · [Alternate community setup](docs/community.md)

## Verification

```powershell
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.venv\Scripts\python.exe manage.py migrate --check
.venv\Scripts\python.exe manage.py test --noinput
.venv\Scripts\python.exe -m pip check
```

## Repository handoff

Commit migrations, application static assets, documentation, `.env.example` and `requirements.txt`. Git ignores local databases, uploads, credentials, virtual environments and collected static output. A pull provides the schema and seed commands. Personal records and uploaded files stay outside Git. The [environment template](.env.example) defaults to local storage and console email. R2 and SMTP are optional.

## Known limitations and handoff

- Fees and team prizes are informational. No payments or transfers are processed.
- The local demo uses SQLite. Production concurrency and external mail delivery require separate testing.
- Publisher art, preset avatars, team crests and home videos ship in each app's static directory. Season profiles reference game art directly. Shared styles, scripts, branding and vendor files live in the project static directory. User uploads use the configured media storage. Keep R2 credentials in the local environment.
- In production, deny direct access to `media/results/` at the web server. The application serves evidence through an authenticated endpoint. Use private storage for confidential uploads.
- Keep the environment, virtual environment, media and local SQLite snapshots out of the submission.

## Scheduled announcements

Open Announcements in the dashboard. The preview counts distinct accounts and shows eligible in-app and email deliveries separately. Demo players receive no email. A maintenance notice does not change registration settings.

Run `python manage.py notify_reminders --watch` in a separate process with the virtual environment active, or run `python manage.py notify_reminders` once per minute. This worker also sends the existing reminders. With `--in-app-only`, scheduled email and mixed-channel announcements wait for a normal run. Times are shown in Riyadh time.

The worker rechecks permissions, audience membership and notification preferences. It never adds accounts outside the approved list. A changed tournament start time for a relative reminder, an expired event reminder or loss of access puts the announcement in Needs review. Email counts indicate submission to the configured mail backend, not delivery to a mailbox.

## Production release

Use the repository root with the Railway Dockerfile builder. Keep Wait for CI
enabled on main. Require the Django CI verify job on pull requests. The workflow
checks code, migrations, tests, a repeated PostgreSQL import and the image build.

Use Railway's private Postgres DATABASE_URL reference and generate a public
domain before deployment. Set DEBUG=False, a unique SECRET_KEY of at least
50 random characters, and LOAD_SHOWCASE=1 only for the initial demonstration.
Set USE_R2_STORAGE=True and provide R2_ACCOUNT_ID, R2_ACCESS_KEY_ID,
R2_SECRET_ACCESS_KEY, R2_MEDIA_BUCKET and R2_PRIVATE_BUCKET. The latter must
remain private. Use a verified DEFAULT_FROM_EMAIL, SUPPORT_EMAIL and a Brevo
BREVO_API_KEY for HTTPS mail. SMTP credentials are not API keys.

The release command runs deployment checks and migrations before starting
Gunicorn. The fixture is a freshly generated fictional season without usable
passwords, real accounts, verification records, reports or inboxes. Loading
skips populated sites. Create the administrator separately with createsuperuser
in the running service. Run python manage.py notify_reminders from a separate
scheduled job sharing the database and mail settings. Avoid duplicate schedules.

Check /healthz/, the homepage, registration, email, file persistence and
restricted evidence after release. Take a database backup before schema changes.
To revert code, redeploy the previous successful Railway deployment after
checking schema compatibility. Restore data separately if required.
