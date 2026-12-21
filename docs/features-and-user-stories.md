# Features & User Stories

GameArena replaces scattered signup messages with a shared tournament record. A captain can return to see the accepted lineup, opponent and result. A host can trace the same entry from registration to the podium.

## Who can do what

| Role | Scope | Boundary |
|---|---|---|
| Visitor | Public listings, search and rankings | Private drafts and account data are excluded |
| Player | Read-only game profiles, bookmarks, participation and reports | Another player's private account cannot be edited |
| Captain | Teams the user leads | Membership changes respect locked entries |
| Organizer | Owned events and registration decisions | Cannot compete or approve their own entry |
| Moderator | Case review, warnings, temporary bans and disputes | Cannot compete or export administrative CSV files |
| Administrator | Authorized platform modules, analytics and escalations | Management operations check action permissions |
| Django staff | Registered models with granted permissions | Staff access is separate from dashboard roles |

## Acceptance scenarios

Each row describes a user goal and an observable outcome. The test links lead to the implementation checks for that area.

| ID | User goal | How to verify completion | Evidence |
|---|---|---|---|
| A1 | Register with an avatar or use a preset so I can identify my account. | Submit valid details, verify the code and sign in again. The profile retains the selected identity. | [Accounts](../apps/accounts/tests.py) |
| A2 | Recover access and choose who sees my player card. | Use the reset flow, then hide the card and check it from a second account. | [Community](../apps/teams/test_community.py) |
| A3 | Apply to organize competitions without losing my player history. | Review eligibility, submit an application and inspect its decision after staff review. | [Applications](../apps/accounts/views.py) |
| G1 | Find compatible games and save favorites. | Filter the catalog, compare titles, save a game and check the saved filter after signing back in. | [Games](../apps/games/tests.py) |
| G2 | View a separate listing for each game. | Only administrators can create, edit or remove game profiles. Players can still view their game data and edit their account. | [Game views](../apps/games/views.py) |
| T1 | Recruit players for a particular game mode. | Invite an eligible user, accept from that account and verify the roster limit and membership. | [Teams](../apps/teams/tests.py) |
| T2 | Coordinate availability before competition. | Inspect team readiness, respond to a friendly challenge and check its state from both teams. | [Team actions](../apps/teams/views.py) |
| E1 | Prepare a tournament privately as an organizer. | Create a draft, edit it, try the URL as another player, then confirm deletion. Published records cannot use draft deletion. | [Lifecycle](../apps/tournaments/tests.py) |
| E2 | Register my team once with the correct players. | Pick a complete lineup. Reject a duplicate player or incompatible team. Verify the registration status in the event. | [Entry rules](../apps/tournaments/services.py) |
| E3 | Start a valid knockout bracket. | Accept four compatible entries, close registration and start. Review the semifinals with a captain. | [Competition](../apps/tournaments/competition.py) |
| E4 | Challenge an incorrect score. | One captain submits, the opponent disputes and a reviewer records a non-tied result. Complete the final and bronze match to see placements. | [Tournament tests](../apps/tournaments/tests.py) |
| E5 | Update details even if a previously selected game is retired. | Change the title while preserving the original catalog choice and registration deadline. | [Editor tests](../apps/tournaments/test_editor.py) |
| P1 | See my progress across tournaments. | Compare placements, podium counts and team prizes to accepted lineups. A team prize does not represent an individual payout. | [Player statistics](../apps/dashboard/services/statistics.py) |
| N1 | Respond to invitations without hunting for the original page. | Open the inbox, act on a pending invitation and try it again. A stale action cannot be accepted twice. | [Inbox tests](../apps/notifications/tests.py) |
| M1 | Report an issue and return to read a reply. | Report a player, team or event from its page. Check the receipt, status and reply in My reports. Internal notes stay private. | [Dashboard](../apps/dashboard/tests.py) |
| M2 | Review misconduct without giving moderators full administration. | Inspect a case, test allowed warning or temporary ban controls and verify the audit history. | [Moderation](../apps/moderation/tests.py) |
| D1 | Identify delayed events before they are forgotten. | Follow the past-end alert. Completed and cancelled events disappear from that queue. | [Workspaces](../apps/dashboard/services/workspace.py) |
| D2 | Feature a tournament from Django Admin. | Search by title, change Featured, save and reload the filtered list. | [Tournament admin](../apps/tournaments/admin.py) |
| G3 | As an administrator, add a game ready for team registration. | Create a three-player title, confirm the 3v3 mode and reject duplicate names regardless of case. | [Game management](../apps/games/tests.py) |
| T3 | As captain, maintain an eligible roster. | Organizers and moderators cannot join, including by accepting old invitations. Duplicate team names and tags show field errors. | [Team tests](../apps/teams/tests.py) |
| E6 | As a participant, compete under an independent organizer. | Reject the host's entry and block approval when a player becomes a moderator after applying. | [Registration](../apps/tournaments/tests.py) |
| E7 | As an organizer, preserve delayed matches. | Pass the end date with an unresolved result. Check that the tournament remains ongoing. Finalize all results to see the saved podium. | [Lifecycle](../apps/tournaments/tests.py) |
| P2 | As a player, understand my ranking. | Filter by game and period. Open the points breakdown and compare the all-time points, win rate, last five matches and game rank with my profile and hub. | [Rankings](../apps/matches/test_rankings.py) |
| P3 | As a visitor, compare teams. | Open a team from the leaderboard and compare opponents and results with the bracket. An archive never counts twice when real fixtures exist. | [History](../apps/matches/services/performance.py) |
| S1 | As a guest, contact support. | Choose a category, enter a reply email and send a request. Keep its reference and check the configured mail backend for replies. | [Support](../apps/main/test_support.py) |
| S2 | As a signed-in user, follow private tickets. | My Tickets appears after the first submission. Another ordinary user cannot view the request or download its screenshot. | [Access checks](../apps/dashboard/views/support.py) |
| S3 | As a reviewer, handle authorized cases. | Moderators see general support and their own tickets. Authorized administrators see all categories. Check the history after a reply. | [Review scope](../apps/main/services/support.py) |
| A4 | As a user, keep my preferred theme. | Switch themes, visit a profile and the dashboard, then reload. The saved theme persists. | [Theme switch](../static/js/base.js) |

## Presentation walkthrough

1. Sign in as a player on a phone. Save a title and switch the theme.
2. Sign in as a host. Save a private draft and copy its URL. Open it as an unrelated player in a second browser profile and show the denied response.
3. Return as the owner, update the draft and demonstrate the two-step delete flow. Use another event for the bracket demonstration.
4. Demonstrate a captain's proposed score and the other captain's dispute. Show the corresponding moderator queue.
5. Finish with a filtered Django Admin list. Each contributor traces a request using the modules linked in the README.

## Targeted announcements

- As an administrator I can reach active accounts, selected users, players without teams, team members, captains, organizers, moderators or selected games. A player in multiple selected games receives one notification.
- As an organizer I can contact participants of my own tournaments, filter registrations by status, and schedule messages before a tournament starts.
- As a moderator I can contact one reporter about an open case or participants of a tournament with an unresolved dispute, subject to my permissions.
- As a sender I can save a draft, preview eligible recipients per channel, confirm a broadcast, cancel a schedule and reuse messages. Editing an approved message requires a new preview.
