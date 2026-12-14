# Community demo

Run these commands from the repository root with the project environment activated.

```sh
python manage.py migrate
python manage.py seed_community --mode competition
python manage.py runserver
```

Open [Teams](http://127.0.0.1:8000/teams/) or [Players](http://127.0.0.1:8000/teams/community/players/). Example profiles include [Vortex](http://127.0.0.1:8000/teams/vortex/) and [RakanX](http://127.0.0.1:8000/teams/community/players/arena_rakanx/).

## Choose a mode before seeding

- Competition creates four complete squads per game, 120 members and 16 free agents. Each game has a completed demo tournament with a historical lineup. Fortnite uses Squad, Overwatch uses 5v5, Rocket League uses 3v3 and EA SPORTS FC uses 2v2.
- For recruitment testing on a separate fresh database, run `python manage.py seed_community --mode recruitment` instead. One player leaves the fourth team in each multiplayer game after the sample tournament. This leaves seven vacancies, seven pending invitations and seven join requests. Solo teams remain intact.

Both modes create 136 sample users with unusable passwords and reserved email addresses. No OTP is sent. Use a normal registered account to create a team, compare players and send invitations. The demo accounts cannot sign in or respond to requests. Use a second real test account to accept an invitation. Demo results count in local platform statistics. Use a development database only.

Running the command again skips an existing demo dataset, including when changing modes. A conflicting username, email, team name or tag stops the initial import and rolls back its database changes. The database stays local.

## Player data

Publishing a card is optional for real accounts. Use Players to publish and the player page to hide it. Recruiting information is available to signed-in users for game profiles marked as looking for a team. Email, birth date and authentication records are excluded.

Tournament participation uses the lineup captured on acceptance. The migration does not infer earlier lineups from current team membership. Historical records before installation without a saved lineup are excluded from player statistics.
