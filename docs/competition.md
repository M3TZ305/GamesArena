# Competition walkthrough

[Setup and sample data](../README.md) · [Features and user stories](features-and-user-stories.md) · [UML](uml.md)

## Personal views

- Use Add to favorites on a game, then open /games/?scope=saved to filter saved titles.
- Open /teams/?scope=requests to respond to invites and applications or cancel an outgoing request. Search team names or tags in the directory.
- My entries lists pending and accepted registrations for current teams in active competitions. Hosting lists events managed by the current organizer and highlights entries waiting for review.
- The organizer application flow grants membership in Organizers. The local setup script configures its tournament permission.

## Walkthrough

1. Open /games/ and choose TEKKEN 8. The selected competition format uses one player per roster, so a captain can register without inviting extra players.
2. As the organizer create a four-team tournament. Set the registration start in the past and the end before the event starts. All form times use Asia/Riyadh. Save the private draft and publish it.
3. As four individual players create separate teams and register through the event page. For larger rosters use /teams/ to request a spot or invite a player by username. The roster locks while an entry is pending or accepted.
4. As organizer review each request, close entries and start when the roster count is complete. An event cannot start with pending entries. Only drafts can be deleted. Published events can be cancelled.
5. Test another account against the private draft URL and the organizer actions. Run `python manage.py test apps.games apps.teams apps.tournaments` for repeatable checks.

## Integration

- Django accounts handle authentication. The Organizers group needs the add tournament permission.
- [Competition](../apps/tournaments/competition.py) seeds the bracket from approved teams, validates decisions and advances winners. [Rankings](../apps/matches/services/leaderboard.py) reads results for the public leaderboard.
- Match evidence is restricted to participating captains, the authorized host and authorized reviewers. Private uploads must stay outside public file hosting.
- SQLite supports the classroom demo. Test concurrent registration on a database with row locking before production use.
