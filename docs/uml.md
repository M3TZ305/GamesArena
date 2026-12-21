# GameArena · UML class diagrams

The eleven diagrams cover all 40 project models and 347 declared fields. A class with no attributes in a diagram is a reference to a class defined in another section or to Django Auth. Click a model name in the index to inspect its Python source.

Each association points from the declaring model to its target. Multiplicity at the arrowhead gives the number of targets per source. PK marks a primary key. Nullable fields allow SQL NULL. Form blank values are a separate Django validation rule. Inherited User fields are included. Automatically generated join tables and reverse accessors are omitted.

| Domain | Models |
|---|---|
| [Accounts and access](#accounts-and-access) | [User](../apps/accounts/models.py), [Profile](../apps/accounts/models.py), [OrganizerApplication](../apps/accounts/models.py), [EmailVerification](../apps/accounts/models.py), [PermissionOverride](../apps/accounts/models.py) |
| [Games and roles](#games-and-roles) | [Game](../apps/games/models.py), [GameMode](../apps/games/models.py), [GameRole](../apps/games/models.py), [PlayerGameProfile](../apps/games/models.py) |
| [Team membership](#team-membership) | [Team](../apps/teams/models.py), [TeamMembership](../apps/teams/models.py), [TeamRequest](../apps/teams/models.py), [TeamAvailability](../apps/teams/models.py) |
| [Community and careers](#community-and-careers) | [PlayerCard](../apps/teams/models.py), [CareerEvent](../apps/teams/models.py), [TeamActivity](../apps/teams/models.py), [Friendly](../apps/teams/models.py) |
| [Registration and attendance](#registration-and-attendance) | [TournamentRegistration](../apps/tournaments/models.py), [TournamentRoster](../apps/teams/models.py), [TeamReadiness](../apps/teams/models.py), [Attendance](../apps/teams/models.py) |
| [Tournament rules and awards](#tournament-rules-and-awards) | [Tournament](../apps/tournaments/models.py), [TournamentPrize](../apps/tournaments/models.py), [TournamentAnnouncement](../apps/tournaments/models.py) |
| [Matches and engagement](#matches-and-engagement) | [Contest](../apps/tournaments/models.py), [ArchivedMatch](../apps/matches/models.py), [TournamentRating](../apps/tournaments/models.py), [TournamentBookmark](../apps/tournaments/models.py) |
| [Inbox](#inbox) | [Notification](../apps/notifications/models.py), [NotificationPreference](../apps/notifications/models.py), [ReminderDelivery](../apps/notifications/models.py) |
| [Support tickets](#support-tickets) | [Ticket](../apps/main/models.py), [TicketUpdate](../apps/main/models.py) |
| [Operations](#operations) | [Announcement](../apps/dashboard/models.py), [AuditLog](../apps/dashboard/models.py), [PlatformSettings](../apps/dashboard/models.py), [Report](../apps/dashboard/models.py) |
| [Moderation](#moderation) | [UserBan](../apps/moderation/models.py), [TeamBan](../apps/moderation/models.py), [Warning](../apps/moderation/models.py) |

## Accounts and access

```mermaid
classDiagram
direction LR
class User {
    +id BigAutoField PK
    +password CharField
    +last_login DateTimeField nullable
    +is_superuser BooleanField
    +username CharField
    +first_name CharField
    +last_name CharField
    +is_staff BooleanField
    +is_active BooleanField
    +date_joined DateTimeField
    +email EmailField
    +session_version PositiveBigIntegerField
    +groups ManyToManyField
    +user_permissions ManyToManyField
}
class Profile {
    +id BigAutoField PK
    +avatar_logo CharField
    +user OneToOneField
    +gaming_name CharField
    +avatar ImageField
    +cover_image ImageField
    +season_art CharField
    +date_of_birth DateField nullable
    +country CharField
    +bio TextField
    +discord_username CharField
    +steam_profile URLField
}
class OrganizerApplication {
    +id BigAutoField PK
    +user ForeignKey
    +reason TextField
    +experience TextField
    +status CharField
    +admin_note TextField
    +reviewed_by ForeignKey nullable
    +created_at DateTimeField
    +reviewed_at DateTimeField nullable
}
class EmailVerification {
    +id BigAutoField PK
    +user OneToOneField
    +email EmailField
    +code_hash CharField
    +nonce CharField
    +expires_at DateTimeField nullable
    +last_sent_at DateTimeField nullable
    +attempts PositiveSmallIntegerField
    +send_history JSONField
    +verified_at DateTimeField nullable
}
class PermissionOverride {
    +id BigAutoField PK
    +user ForeignKey
    +permission ForeignKey
    +effect CharField
}
User "0..*" --> "0..*" Group : groups
User "0..*" --> "0..*" Permission : user_permissions
Profile "0..1" --> "1" User : user
OrganizerApplication "0..*" --> "1" User : user
OrganizerApplication "0..*" --> "0..1" User : reviewed_by
EmailVerification "0..1" --> "1" User : user
PermissionOverride "0..*" --> "1" User : user
PermissionOverride "0..*" --> "1" Permission : permission
```

## Games and roles

```mermaid
classDiagram
direction LR
class Game {
    +id BigAutoField PK
    +name CharField
    +slug SlugField
    +description TextField
    +category CharField
    +platform CharField
    +team_size PositiveSmallIntegerField
    +cover ImageField
    +is_active BooleanField
    +saved_by ManyToManyField
}
class GameMode {
    +id BigAutoField PK
    +game ForeignKey
    +name CharField
    +team_size PositiveSmallIntegerField
    +is_active BooleanField
}
class GameRole {
    +id BigAutoField PK
    +game ForeignKey
    +name CharField
    +is_active BooleanField
}
class PlayerGameProfile {
    +id BigAutoField PK
    +user ForeignKey
    +game ForeignKey
    +rank CharField
    +specialty CharField
    +alias CharField
    +preferred_mode ForeignKey nullable
    +platform CharField
    +skill CharField
    +region CharField
    +language CharField
    +goal CharField
    +availability CharField
    +looking BooleanField
    +updated_at DateTimeField
    +roles ManyToManyField
}
Game "0..*" --> "0..*" User : saved_by
GameMode "0..*" --> "1" Game : game
GameRole "0..*" --> "1" Game : game
PlayerGameProfile "0..*" --> "1" User : user
PlayerGameProfile "0..*" --> "1" Game : game
PlayerGameProfile "0..*" --> "0..1" GameMode : preferred_mode
PlayerGameProfile "0..*" --> "0..*" GameRole : roles
```

## Team membership

```mermaid
classDiagram
direction LR
class Team {
    +id BigAutoField PK
    +reserve_slots PositiveSmallIntegerField
    +demo_index PositiveSmallIntegerField nullable
    +game_mode ForeignKey nullable
    +goal CharField
    +platform CharField
    +skill CharField
    +region CharField
    +language CharField
    +name CharField
    +tag CharField
    +slug SlugField
    +game ForeignKey
    +captain ForeignKey
    +logo ImageField
    +description TextField
    +is_recruiting BooleanField
    +created_at DateTimeField
    +saved_by ManyToManyField
    +wanted_roles ManyToManyField
    +members ManyToManyField
}
class TeamMembership {
    +id BigAutoField PK
    +team ForeignKey
    +user ForeignKey
    +role ForeignKey nullable
    +joined_at DateTimeField
}
class TeamRequest {
    +id BigAutoField PK
    +team ForeignKey
    +user ForeignKey
    +kind CharField
    +status CharField
    +created_at DateTimeField
    +responded_at DateTimeField nullable
}
class TeamAvailability {
    +id BigAutoField PK
    +team ForeignKey
    +day CharField
    +window CharField
}
Team "0..*" --> "0..1" GameMode : game_mode
Team "0..*" --> "1" Game : game
Team "0..*" --> "1" User : captain
Team "0..*" --> "0..*" User : saved_by
Team "0..*" --> "0..*" GameRole : wanted_roles
Team "0..*" --> "0..*" User : members via TeamMembership
TeamMembership "0..*" --> "1" Team : team
TeamMembership "0..*" --> "1" User : user
TeamMembership "0..*" --> "0..1" GameRole : role
TeamRequest "0..*" --> "1" Team : team
TeamRequest "0..*" --> "1" User : user
TeamAvailability "0..*" --> "1" Team : team
```

## Community and careers

```mermaid
classDiagram
direction LR
class PlayerCard {
    +id BigAutoField PK
    +availability CharField
    +previous_handle CharField nullable
    +user OneToOneField
    +public BooleanField
    +demo_index PositiveSmallIntegerField nullable
    +pinned ManyToManyField
    +watchers ManyToManyField
}
class CareerEvent {
    +id BigAutoField PK
    +player ForeignKey
    +team ForeignKey nullable
    +team_name CharField
    +action CharField
    +joined DateTimeField nullable
    +happened DateTimeField
}
class TeamActivity {
    +id BigAutoField PK
    +team ForeignKey
    +message TextField
    +private BooleanField
    +created_at DateTimeField
}
class Friendly {
    +id BigAutoField PK
    +host ForeignKey
    +guest ForeignKey
    +starts DateTimeField
    +status CharField
}
PlayerCard "0..1" --> "1" User : user
PlayerCard "0..*" --> "0..*" Tournament : pinned
PlayerCard "0..*" --> "0..*" User : watchers
CareerEvent "0..*" --> "1" User : player
CareerEvent "0..*" --> "0..1" Team : team
TeamActivity "0..*" --> "1" Team : team
Friendly "0..*" --> "1" Team : host
Friendly "0..*" --> "1" Team : guest
```

## Registration and attendance

```mermaid
classDiagram
direction LR
class TournamentRegistration {
    +id BigAutoField PK
    +tournament ForeignKey
    +team ForeignKey
    +status CharField
    +checked_in_at DateTimeField nullable
    +offer_until DateTimeField nullable
    +placement PositiveSmallIntegerField nullable
    +registered_at DateTimeField
    +reviewed_at DateTimeField nullable
    +rejection_reason CharField
}
class TournamentRoster {
    +id BigAutoField PK
    +entry ForeignKey
    +player ForeignKey
    +role CharField
    +captain BooleanField
    +approved_at DateTimeField
}
class TeamReadiness {
    +id BigAutoField PK
    +entry ForeignKey
    +starts DateTimeField
    +ends DateTimeField nullable
    +created_at DateTimeField
    +current BooleanField
}
class Attendance {
    +id BigAutoField PK
    +round ForeignKey
    +player ForeignKey
    +answer CharField
    +answered_at DateTimeField nullable
}
TournamentRegistration "0..*" --> "1" Tournament : tournament
TournamentRegistration "0..*" --> "1" Team : team
TournamentRoster "0..*" --> "1" TournamentRegistration : entry
TournamentRoster "0..*" --> "1" User : player
TeamReadiness "0..*" --> "1" TournamentRegistration : entry
Attendance "0..*" --> "1" TeamReadiness : round
Attendance "0..*" --> "1" User : player
```

## Tournament rules and awards

```mermaid
classDiagram
direction LR
class Tournament {
    +id BigAutoField PK
    +region CharField
    +platform CharField
    +mode CharField
    +venue CharField
    +end_date DateTimeField nullable
    +check_in_start DateTimeField nullable
    +check_in_end DateTimeField nullable
    +featured BooleanField
    +is_suspended BooleanField
    +created_at DateTimeField
    +game_mode ForeignKey nullable
    +title CharField
    +slug SlugField
    +game ForeignKey
    +organizer ForeignKey
    +banner ImageField
    +description TextField
    +rules TextField
    +max_teams PositiveSmallIntegerField
    +season_key CharField nullable
    +entry_fee DecimalField
    +prize_pool DecimalField
    +registration_start DateTimeField
    +registration_end DateTimeField
    +start_date DateTimeField
    +status CharField
    +winner ForeignKey nullable
    +recruiting ManyToManyField
}
class TournamentPrize {
    +id BigAutoField PK
    +tournament ForeignKey
    +place PositiveSmallIntegerField
    +amount DecimalField
}
class TournamentAnnouncement {
    +id BigAutoField PK
    +tournament ForeignKey
    +body TextField
    +pinned BooleanField
    +created_at DateTimeField
}
Tournament "0..*" --> "0..1" GameMode : game_mode
Tournament "0..*" --> "1" Game : game
Tournament "0..*" --> "1" User : organizer
Tournament "0..*" --> "0..1" Team : winner
Tournament "0..*" --> "0..*" Team : recruiting
TournamentPrize "0..*" --> "1" Tournament : tournament
TournamentAnnouncement "0..*" --> "1" Tournament : tournament
```

## Matches and engagement

```mermaid
classDiagram
direction LR
class ArchivedMatch {
    +id BigAutoField PK
    +tournament ForeignKey
    +stage PositiveSmallIntegerField
    +slot PositiveSmallIntegerField
    +winner ForeignKey
    +loser ForeignKey
}
class Contest {
    +id BigAutoField PK
    +tournament ForeignKey
    +stage PositiveSmallIntegerField
    +slot PositiveSmallIntegerField
    +left ForeignKey
    +right ForeignKey
    +left_score PositiveSmallIntegerField nullable
    +right_score PositiveSmallIntegerField nullable
    +reporter ForeignKey nullable
    +reviewer ForeignKey nullable
    +proof ImageField
    +dispute CharField
}
class TournamentRating {
    +id BigAutoField PK
    +tournament ForeignKey
    +player ForeignKey
    +score PositiveSmallIntegerField
}
class TournamentBookmark {
    +id BigAutoField PK
    +tournament ForeignKey
    +user ForeignKey
}
ArchivedMatch "0..*" --> "1" Tournament : tournament
ArchivedMatch "0..*" --> "1" TournamentRegistration : winner
ArchivedMatch "0..*" --> "1" TournamentRegistration : loser
Contest "0..*" --> "1" Tournament : tournament
Contest "0..*" --> "1" TournamentRegistration : left
Contest "0..*" --> "1" TournamentRegistration : right
Contest "0..*" --> "0..1" User : reporter
Contest "0..*" --> "0..1" User : reviewer
TournamentRating "0..*" --> "1" Tournament : tournament
TournamentRating "0..*" --> "1" User : player
TournamentBookmark "0..*" --> "1" Tournament : tournament
TournamentBookmark "0..*" --> "1" User : user
```

## Inbox

```mermaid
classDiagram
direction LR
class Notification {
    +id BigAutoField PK
    +recipient ForeignKey
    +category CharField
    +priority CharField
    +action_kind CharField
    +reference PositiveBigIntegerField nullable
    +expires_at DateTimeField nullable
    +handled BooleanField
    +title CharField
    +message TextField
    +url CharField
    +read_at DateTimeField nullable
    +created_at DateTimeField
}
class NotificationPreference {
    +id BigAutoField PK
    +user OneToOneField
    +in_app_enabled BooleanField
    +channels JSONField
    +email_enabled BooleanField
}
class ReminderDelivery {
    +id BigAutoField PK
    +recipient ForeignKey
    +token CharField
}
Notification "0..*" --> "1" User : recipient
NotificationPreference "0..1" --> "1" User : user
ReminderDelivery "0..*" --> "1" User : recipient
```

## Support tickets

A guest request stores a reply email and has no account owner. Signed-in requests belong to the submitting user. Removing a reviewer preserves the updates with a null author.

```mermaid
classDiagram
direction LR
class Ticket {
    +id BigAutoField PK
    +owner ForeignKey nullable
    +guest_email EmailField
    +category CharField
    +subject CharField
    +message TextField
    +attachment FileField
    +status CharField
    +created DateTimeField
    +updated DateTimeField
}
class TicketUpdate {
    +id BigAutoField PK
    +ticket ForeignKey
    +author ForeignKey nullable
    +status CharField
    +message TextField
    +created DateTimeField
    +email_sent BooleanField
}
Ticket "0..*" --> "0..1" User : owner
TicketUpdate "0..*" --> "1" Ticket : ticket
TicketUpdate "0..*" --> "0..1" User : author
```

## Operations

```mermaid
classDiagram
direction LR
class Announcement {
    +id BigAutoField PK
    +author ForeignKey nullable
    +status CharField
    +submission UUIDField unique
    +payload JSONField
    +audience_label TextField
    +recipients JSONField
    +scheduled_at DateTimeField nullable
    +sent_at DateTimeField nullable
    +created_at DateTimeField
    +in_app_count PositiveIntegerField
    +email_count PositiveIntegerField
    +email_failed PositiveIntegerField
}
Announcement "0..*" --> "0..1" User : author
class AuditLog {
    +id BigAutoField PK
    +actor ForeignKey nullable
    +actor_username CharField
    +action CharField
    +target_type CharField
    +target_id CharField
    +description TextField
    +created_at DateTimeField
}
class PlatformSettings {
    +id BigAutoField PK
    +platform_name CharField
    +support_email EmailField
    +announcement CharField
    +maintenance_mode BooleanField
    +registration_enabled BooleanField
    +organizer_applications_enabled BooleanField
    +team_creation_enabled BooleanField
    +tournament_creation_enabled BooleanField
    +tournament_registration_enabled BooleanField
    +default_ban_days PositiveSmallIntegerField
    +custom_bans_enabled BooleanField
    +permanent_bans_enabled BooleanField
    +organizer_minimum_age PositiveSmallIntegerField
    +organizer_cooldown_days PositiveSmallIntegerField
    +organizer_profile_required BooleanField
    +organizer_discord_required BooleanField
    +updated_at DateTimeField
}
class Report {
    +id BigAutoField PK
    +reporter ForeignKey
    +subject CharField
    +details TextField
    +status CharField
    +reviewer ForeignKey nullable
    +response CharField
    +created_at DateTimeField
    +reviewed_at DateTimeField nullable
}
AuditLog "0..*" --> "0..1" User : actor
Report "0..*" --> "1" User : reporter
Report "0..*" --> "0..1" User : reviewer
```

## Moderation

```mermaid
classDiagram
direction LR
class UserBan {
    +id BigAutoField PK
    +banned_by ForeignKey nullable
    +reason TextField
    +created_at DateTimeField
    +expires_at DateTimeField nullable
    +revoked_at DateTimeField nullable
    +revoked_by ForeignKey nullable
    +revoke_reason TextField
    +user ForeignKey
}
class TeamBan {
    +id BigAutoField PK
    +banned_by ForeignKey nullable
    +reason TextField
    +created_at DateTimeField
    +expires_at DateTimeField nullable
    +revoked_at DateTimeField nullable
    +revoked_by ForeignKey nullable
    +revoke_reason TextField
    +team ForeignKey
    +disbanded BooleanField
}
class Warning {
    +id BigAutoField PK
    +user ForeignKey nullable
    +team ForeignKey nullable
    +issued_by ForeignKey nullable
    +reason TextField
    +created_at DateTimeField
}
UserBan "0..*" --> "0..1" User : banned_by
UserBan "0..*" --> "0..1" User : revoked_by
UserBan "0..*" --> "1" User : user
TeamBan "0..*" --> "0..1" User : banned_by
TeamBan "0..*" --> "0..1" User : revoked_by
TeamBan "0..*" --> "1" Team : team
Warning "0..*" --> "0..1" User : user
Warning "0..*" --> "0..1" Team : team
Warning "0..*" --> "0..1" User : issued_by
```
