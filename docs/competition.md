# GameArena competition apps

## Local setup

Use the team's Python environment and install `requirements.txt`. Create a local `.env` based on `.env.example` with a fresh secret, localhost hosts and DEBUG enabled for development only.

```sh
python manage.py migrate
python manage.py setup_groups
python manage.py seed_arena
python manage.py createsuperuser
python manage.py runserver
```

The repeatable seed command adds six games and an **Organizers** group. It does not create accounts or grant privileges to existing players. Register players at /accounts/register/. A superuser can assign an account to Organizers in Admin → Users → Groups. This grants tournaments.add_tournament. Only the owner manages an event. Admin users with games.add_game, games.change_game or games.delete_game can use the corresponding game catalog controls.

## Personal views

- Use Add to favorites on a game, then open /games/?scope=saved to filter saved titles.
- Open /teams/?scope=requests to respond to invites and applications or cancel an outgoing request. Search team names or tags in the directory.
- My entries lists pending and accepted registrations for current teams in active competitions. Hosting lists events managed by the current organizer and highlights entries waiting for review.
- The organizer application flow grants membership in Organizers. Run both setup commands on a fresh installation to configure its tournament permission.

## Walkthrough

1. Open /games/ and choose TEKKEN 8. The selected competition format uses one player per roster, so a captain can register without inviting extra players.
2. As the organizer create a four-team tournament. Set the registration start in the past and the end before the event starts. All form times use Asia/Riyadh. Save the private draft and publish it.
3. As four individual players create separate teams and register through the event page. For larger rosters use /teams/ to request a spot or invite a player by username. The roster locks while an entry is pending or accepted.
4. As organizer review each request, close entries and start when the roster count is complete. An event cannot start with pending entries. Only drafts can be deleted. Published events can be cancelled.
5. Test another account against the private draft URL and the organizer actions. Run `python manage.py test apps.games apps.teams apps.tournaments` for repeatable checks.

## Integration

- The temporary `apps.arena_access` URL include provides sign-up, sign-in and POST sign-out until the accounts team supplies its own named routes. Replace the include in gamearena/urls.py when those routes land.
- The matches app can use `apps.tournaments.services.participants(event)` to read accepted teams in submission order. Starting sets status to ongoing. Match seeding, result processing and completion belong to the matches app. No bracket is created by this module.
- Game thumbnails are local display copies of publisher assets. See `apps/games/catalog.py` for the official page and CDN origin for each. The originals and user uploads are not committed. Verify redistribution terms before public launch.
- Back up local media separately. Current development uploads are public team logos and game or event covers. No private documents should be uploaded.
- SQLite is intended for local work. Before running concurrent tournament signups in production, test the transactional checks with a database supporting row locking.

## User stories

- As a player I can filter by platform and genre, then find open teams for a game.
- As captain I can review join requests and see why a roster is ineligible before registration.
- As organizer I can privately prepare an event, publish it and approve only complete rosters.
- As staff I can find a tournament in Admin by game, organizer or status.

## Model relationships

```mermaid
erDiagram
    Game ||--o{ Team : supports
    Game ||--o{ Tournament : features
    User ||--o{ Team : captains
    User ||--o{ TeamMembership : joins
    Team ||--o{ TeamMembership : contains
    User ||--o{ TeamRequest : receives_or_requests
    Team ||--o{ TeamRequest : handles
    User ||--o{ Tournament : organizes
    Team ||--o{ TournamentRegistration : submits
    Tournament ||--o{ TournamentRegistration : receives
    Team o|--o{ Tournament : wins
```
