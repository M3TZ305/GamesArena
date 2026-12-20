# Features & User Stories

GameArena replaces scattered signup messages with a shared tournament record. A captain can return to see the accepted lineup, opponent and result. A host can trace the same entry from registration to the podium.

## Who can do what

| Role | Scope | Boundary |
|---|---|---|
| Visitor | Public listings, search and rankings | Private drafts and account data are excluded |
| Player | Personal game profiles, bookmarks, participation and reports | Another player's private account cannot be edited |
| Captain | Teams the user leads | Membership changes respect locked entries |
| Organizer | Owned events and registration decisions | An organizer cannot manage another host's event |
| Moderator | Case review, warnings, temporary bans and disputes | Restricted management and no administrative CSV export |
| Administrator | Authorized platform modules, analytics and escalations | Management operations check action permissions |
| Django staff | Registered models with granted permissions | Staff access is separate from dashboard roles |

## Acceptance scenarios

Each row describes a user goal and an observable outcome. The test links lead to the implementation checks for that area.

| ID | As a user, I want to… | How to verify completion | Evidence |
|---|---|---|---|
| A1 | Register with an avatar or use a preset so I can identify my account. | Submit valid details, verify the code and sign in again. The profile retains the selected identity. | [Accounts](../apps/accounts/tests.py) |
| A2 | Recover access and choose who sees my player card. | Use the reset flow, then hide the card and check it from a second account. | [Community](../apps/teams/test_community.py) |
| A3 | Apply to organize competitions without losing my player history. | Review eligibility, submit an application and inspect its decision after staff review. | [Applications](../apps/accounts/views.py) |
| G1 | Find compatible games and save favorites. | Filter the catalog, compare titles, save a game and check the saved filter after signing back in. | [Games](../apps/games/tests.py) |
| G2 | Maintain a separate listing for each game. | Create, view, edit and remove a game profile. The account and other listings remain. | [Game views](../apps/games/views.py) |
| T1 | Recruit players for a particular game mode. | Invite an eligible user, accept from that account and verify the roster limit and membership. | [Teams](../apps/teams/tests.py) |
| T2 | Coordinate availability before competition. | Inspect team readiness, respond to a friendly challenge and check its state from both teams. | [Team actions](../apps/teams/views.py) |
| E1 | Prepare a tournament privately as an organizer. | Create a draft, edit it, try the URL as another player, then confirm deletion. Published records cannot use draft deletion. | [Lifecycle](../apps/tournaments/tests.py) |
| E2 | Register my team once with the correct players. | Pick a complete lineup. Reject a duplicate player or incompatible team. Verify the registration status in the event. | [Entry rules](../apps/tournaments/services.py) |
| E3 | Start a valid knockout bracket. | Accept four compatible entries, close registration and start. Review the semifinals with a captain. | [Competition](../apps/tournaments/competition.py) |
| E4 | Challenge an incorrect score. | One captain submits, the opponent disputes and a reviewer records a non-tied result. Complete the final and bronze match to see placements. | [Tournament tests](../apps/tournaments/tests.py) |
| E5 | Update details even if a previously selected game is retired. | Change the title while preserving the original catalog choice and registration deadline. | [Editor tests](../apps/tournaments/test_editor.py) |
| P1 | See my progress across tournaments. | Compare placements, podium counts and team prizes to accepted lineups. A team prize does not represent an individual payout. | [Player statistics](../apps/dashboard/services/statistics.py) |
| N1 | Respond to invitations without hunting for the original page. | Open the inbox, act on a pending invitation and try it again. A stale action cannot be accepted twice. | [Inbox tests](../apps/notifications/tests.py) |
| M1 | Report an issue and return to read a reply. | Submit from the player workspace. A moderator escalates and an administrator responds. Internal notes stay private. | [Dashboard](../apps/dashboard/tests.py) |
| M2 | Review misconduct without giving moderators full administration. | Inspect a case, test allowed warning or temporary ban controls and verify the audit history. | [Moderation](../apps/moderation/tests.py) |
| D1 | Identify delayed events before they are forgotten. | Follow the past-end alert. Completed and cancelled events disappear from that queue. | [Workspaces](../apps/dashboard/services/workspace.py) |
| D2 | Feature a tournament from Django Admin. | Search by title, change Featured, save and reload the filtered list. | [Tournament admin](../apps/tournaments/admin.py) |

## Presentation walkthrough

1. Show the discovery page on a phone. Save a title and switch the theme.
2. Sign in as a host. Save a private draft and copy its URL. Open it as an unrelated player in a second browser profile and show the denied response.
3. Return as the owner, update the draft and demonstrate the two-step delete flow. Use another event for the bracket demonstration.
4. Demonstrate a captain's proposed score and the other captain's dispute. Show the corresponding moderator queue.
5. Finish with a filtered Django Admin list. Each contributor traces a request using the modules linked in the README.
