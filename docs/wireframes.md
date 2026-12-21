# GameArena · Wireframes

The 46 sketches below cover shared layouts, dialogs and feedback screens. The route index lists all 92 application paths and the Django Admin entry point. Pages with the same layout share a sketch. Each card reads from top to bottom. The route tables also include actions, downloads, dialogs and redirects attached to that screen. They do not represent additional standalone pages.

The header includes the light and dark theme switch. On small screens the menu collapses, columns stack, and tables scroll inside their panels. Dashboard pages use a workspace sidebar. All forms reserve space for errors and feedback. The 400, 403, 404 and 500 screens share a status heading, recovery message and home and support links.

## Public discovery

![Public discovery](wireframes/01.svg)

| Screen | Routes and attached controls |
|---|---|
| Home | `/` |
| Search | `/search/` |
| Leaderboard | `/matches/leaderboard/` |
| About / Terms / Privacy | `/about/` · `/terms/` · `/privacy/` |
| Contact and support | `/contact/` · `/support/` |

## Accounts

![Accounts](wireframes/02.svg)

| Screen | Routes and attached controls |
|---|---|
| Sign up | `/accounts/register/` · `/accounts/check-username/` |
| Verify or resume | `/accounts/verify-email/` · `/accounts/resend-otp/` · `/accounts/resume-registration/` |
| Sign in and sign out | `/accounts/login/` · `/accounts/logout/` |
| Reset or change password | `/accounts/password-reset/` · `/accounts/reset/<uidb64>/<token>/` · `/accounts/password-change/` |
| Password status | `/accounts/password-reset/done/` · `/accounts/reset/done/` · `/accounts/password-change/done/` |
| My profile | `/accounts/profile/` · `/accounts/profile/edit/` |

## Organizer applications

![Organizer applications](wireframes/03.svg)

| Screen | Routes and attached controls |
|---|---|
| Become an organizer | `/accounts/organizer/` |
| Application editor | `/accounts/organizer/apply/` · `/accounts/organizer/applications/<int:pk>/edit/` |
| My applications | `/accounts/organizer/applications/` · `/accounts/organizer/applications/<int:pk>/cancel/` |

## Game catalog

![Game catalog](wireframes/04.svg)

| Screen | Routes and attached controls |
|---|---|
| Browse games | `/games/` · `/games/<slug:slug>/save/` |
| Game hub | `/games/<slug:slug>/` · `/games/<slug:slug>/invite/` |
| Game profile (administrator only) | `/games/<slug:slug>/profile/` |
| Compare games | `/games/compare/side-by-side/` |

## Teams and players

![Teams and players](wireframes/05.svg)

| Screen | Routes and attached controls |
|---|---|
| Team directory | `/teams/` · `/teams/<slug:slug>/action/` |
| Team editor | `/teams/create/` · `/teams/<slug:slug>/edit/` |
| Team profile | `/teams/<slug:slug>/` · `/teams/<slug:slug>/friendly/` · `/teams/<slug:slug>/delete/` |
| Find players | `/teams/community/players/` · `/teams/community/players/<str:username>/watch/` |
| Player profile | `/teams/community/players/<str:username>/` · `/teams/community/customize/` · `/teams/community/visibility/` |
| Compare players or teams | `/teams/community/compare/` · `/teams/community/compare/teams/` |

## Tournament lifecycle

![Tournament lifecycle](wireframes/06.svg)

| Screen | Routes and attached controls |
|---|---|
| Find tournaments | `/tournaments/` |
| Calendar | `/tournaments/schedule/calendar/` |
| Tournament editor | `/tournaments/create/` · `/tournaments/<slug:slug>/edit/` |
| Tournament room | `/tournaments/<slug:slug>/` · `/tournaments/<slug:slug>/action/` · `/tournaments/<slug:slug>/rating/` · `/tournaments/matches/<int:pk>/evidence/` · `/tournaments/<slug:slug>/participants.csv` |
| Delete draft | `/tournaments/<slug:slug>/delete/` |

## Personal workspaces

![Personal workspaces](wireframes/07.svg)

| Screen | Routes and attached controls |
|---|---|
| Player hub | `/dashboard/player/` |
| Captain workspace | `/dashboard/captain/` |
| Organizer workspace | `/dashboard/organizer/` · `/tournaments/organizer/dashboard/` |
| My reports | `/dashboard/reports/` |
| Notification inbox | `/notifications/` · `/notifications/dropdown/` · `/notifications/actions/<str:operation>/` · `/notifications/<int:pk>/<str:operation>/` |

## Staff workspaces

![Staff workspaces](wireframes/08.svg)

| Screen | Routes and attached controls |
|---|---|
| Administration | `/dashboard/administrator/` · `/dashboard/` |
| Moderation | `/dashboard/moderation/` |
| Analytics | `/dashboard/administrator/analytics/` |
| Announcement center | `/dashboard/announcements/` lists sent messages, scheduled messages, drafts, cancellations and items needing review. |
| Announcement dialog | `/dashboard/announcements/compose/` shows audience, message and preview in sequence. Cancel a schedule via `/dashboard/announcements/<int:pk>/cancel/`. |
| Management lists | `/dashboard/administrator/manage/<str:section>/` |
| Record and action dialog | `/dashboard/administrator/record/<str:section>/<int:pk>/` · `/dashboard/administrator/manage/<str:section>/<int:pk>/<str:action>/` |
| Catalog administration | `/dashboard/administrator/games/` · `/dashboard/administrator/game-config/<str:kind>/` · `/games/<slug:slug>/delete/` |
| Catalog editor | `/dashboard/administrator/games/add/` · `/dashboard/administrator/games/<int:pk>/edit/` · `/dashboard/administrator/games/<int:pk>/status/` · `/dashboard/administrator/game-config/<str:kind>/add/` · `/dashboard/administrator/game-config/<str:kind>/<int:pk>/edit/` · `/dashboard/administrator/game-config/<str:kind>/<int:pk>/status/` · `/games/create/` · `/games/<slug:slug>/edit/` |
| Django Admin | `/admin/` |

## Support, reporting and recovery

![Ticket inbox, ticket detail, contextual report dialog and error pages](wireframes/09.svg)

| Screen | Routes and attached controls |
|---|---|
| Ticket inbox | `/dashboard/support/` opens My Tickets, Support Tickets or Support Management according to access. |
| Ticket detail | `/dashboard/support/<int:pk>/` and protected screenshot download at `/dashboard/support/<int:pk>/attachment/`. Reviewers can update eligible requests. |
| Report dialog | `/dashboard/reports/<str:kind>/<int:target_id>/` identifies the subject. Signed-in users can submit from the original page and track the outcome in My reports. |
| Error and recovery | HTTP 400, 403, 404 and 500 share a layout with a status, guidance, theme control and recovery links. |
