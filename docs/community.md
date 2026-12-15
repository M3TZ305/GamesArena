# Community demo

Run these commands from the repository root with the project environment activated.

```sh
python manage.py migrate
python manage.py seed_community --mode competition
python manage.py runserver
```

Open [Teams](http://127.0.0.1:8000/teams/) or [Players](http://127.0.0.1:8000/teams/community/players/). Example profiles include [Vortex Five](http://127.0.0.1:8000/teams/vortex/) and [G-Rakan](http://127.0.0.1:8000/teams/community/players/g-rakan/).

Existing demo databases can run `python manage.py refresh_demo_names` after migration. This retains IDs, team URLs and previous demo player links.

## Choose a mode before seeding

- Competition creates four complete squads per game, 120 members and 16 free agents. Each game has a completed demo tournament with a historical lineup. Fortnite uses Squad, Overwatch uses 5v5, Rocket League uses 3v3 and EA SPORTS FC uses 2v2.
- For recruitment testing on a separate fresh database, run `python manage.py seed_community --mode recruitment` instead. One player leaves the fourth team in each multiplayer game after the sample tournament. This leaves seven vacancies, seven pending invitations and seven join requests. Solo teams remain intact.

Both modes create 136 sample users with unusable passwords and reserved email addresses. No OTP is sent. Use a normal registered account to create a team, compare players and send invitations. By default, the demo accounts cannot sign in or respond to requests. Use a second real test account to accept an invitation. Demo results count in local platform statistics. Use a development database only.

Running the command again skips an existing demo dataset, including when changing modes. A conflicting username, email, team name or tag stops the initial import and rolls back its database changes. The database stays local.

## Player data

Publishing a card is optional for real accounts. Use Players to publish and the player page to hide it. Recruiting information is available to signed-in users for game profiles marked as looking for a team. Email, birth date and authentication records are excluded.

Tournament participation uses the lineup captured on acceptance. The migration does not infer earlier lineups from current team membership. Historical records before installation without a saved lineup are excluded from player statistics.


## Local competition season

After seeding a full competition community, run `python manage.py seed_season` in a DEBUG SQLite environment.
It upgrades the eight original cups, keeps their winners and redirects their previous URLs.
The first run builds 88 completed events, four active events, four confirmed draws and 16 upcoming open cups.
Use `python manage.py seed_season --watch` alongside the server for five-minute updates. A one-shot run catches
up after a break. The simulation skips results with real participants and does not manage user-created events.
All entry fees and awards are illustrative SAR values. No payment is taken. Podium splits are 55/30/15,
with equal virtual shares for the players on each recorded tournament lineup.


## Local player login

For a private development checkout, activate the virtual environment and run:

```sh
python manage.py migrate
python manage.py setup_season_players
```

The command prepares the community and profiles, then enables the 136 fictional players and marks
their reserved emails verified locally. Enter the agreed test password twice at the hidden prompts.
Each player gets a separate salted Django hash. Existing passwords are preserved on repeat runs.
Sign in with the username shown on a player card, for example `g-rakan`.
Keep this database on your own machine and never use it for deployment.
For the tournament history on a new database, run `python manage.py seed_season` afterwards.

## Private player profiles

After seeding the community, run `python manage.py seed_player_profiles` in local development.
It completes only season accounts with reserved emails and unusable passwords. The command reuses the
existing roster icons and game covers under local media, and creates fictional personal details and
unlinked contact placeholders. Run it again to restore missing season media. No credentials are created.
Public identities use the account gaming name and avatar. Private players keep their public card hidden.
An explicit recruitment listing can still display its separate in-game alias.
