"""GameArena tournament formats. Stage 2 is the grand final, stage 3 is bronze."""
from django.core.exceptions import ValidationError


# Winning score in normal rounds and in the grand final, plus the scoring unit.
SERIES = {
    "valorant": (2, 2, "maps"),
    "counter-strike-2": (1, 2, "maps"),
    "league-of-legends": (2, 2, "games"),
    "overwatch": (3, 3, "maps"),
    "rocket-league": (3, 4, "games"),
    "tekken-8": (3, 3, "games"),
    "fortnite": (2, 2, "heats"),
}


def match_rules(slug, size):
    if slug == "fortnite" and size in (2, 4):
        party = "Duo" if size == 2 else "Squad"
        return (
            f"{party}: enter each heat together as a party of {size} in the same lobby as your opponent.",
            "Play up to three heats. The party with more eliminations wins the heat. "
            "If tied, the better placement wins. Replay the heat if both values match.",
            "Keep the placement and elimination screens. Report heats won, not eliminations. First to two wins.",
        )
    if slug == "overwatch" and size in (5, 6):
        tanks = "one tank" if size == 5 else "two tanks"
        return (
            f"Use {tanks}, two damage players and two supports per team. Lock roles for each map.",
            "Start on Control. The losing team picks the next unplayed map and the winner chooses side.",
            "Drawn maps award no point. Play another Control map to break a draw. First to three map wins.",
        )
    if slug == "rocket-league" and size in (1, 2, 3):
        return (
            f"Play {size}v{size} in a private Soccar match. Use a standard arena, default settings and no bots.",
            "Play five minutes per game. A tie goes to sudden-death overtime. The first goal ends overtime.",
            "Report games won, not goals. First to three wins, except the grand final which is first to four.",
        )
    if slug == "ea-sports-fc" and size in (1, 2):
        return (
            "Play head-to-head with one controller per side." if size == 1 else
            "Play co-op with two human players controlling each side. Both partners must finish the match.",
            "Use standard club squads, six-minute halves and no custom players. Keep the selected club for both halves.",
            "Play extra time and then penalties if level. Report goals after extra time. "
            "For a shootout, add one deciding goal to the winner and retain the penalty screen.",
        )
    if slug == "valorant" and size == 5:
        return (
            "Play a standard custom 5v5 with cheats off. Veto maps down to three, then each captain picks one.",
            "The opponent chooses the starting side on each pick. Use the remaining map as the decider.",
            "Enable win-by-two overtime. Report maps won, not rounds. The first team to win two maps advances.",
        )
    if slug == "counter-strike-2" and size == 5:
        return (
            "Use 5v5 competitive bomb defusal. Alternate map bans until one map remains, or three for the final.",
            "Play 12 rounds per half. At 12-12, play six-round overtime blocks, switching sides after three rounds.",
            "Report maps won. Play one map in every round including bronze. The grand final is first to two maps.",
        )
    if slug == "league-of-legends" and size == 5:
        return (
            "Play 5v5 Tournament Draft on Summoner's Rift. Complete champion picks and bans in the client.",
            "The higher seed selects side for game one. Alternate side selection for each subsequent game.",
            "A destroyed Nexus or a surrender ends the game. Report games won, not kills. First to two wins.",
        )
    if slug == "tekken-8" and size == 1:
        return (
            "Play 1v1 with 60-second rounds. Win three rounds to take a game. Use random stage selection.",
            "The winner keeps their character. Only the loser may switch characters between games.",
            "Report games won, not rounds. First to three games wins the set.",
        )
    return ()


def validate_score(event, stage, left, right):
    if left is None or right is None or min(left, right) < 0:
        raise ValidationError("Enter both scores as non-negative numbers.")
    if left == right:
        raise ValidationError("A knockout match needs a winner.")
    slug = event.game.slug
    if slug in SERIES and match_rules(slug, event.capacity):
        normal, final, unit = SERIES[slug]
        target = final if stage == 2 else normal
        if max(left, right) != target:
            raise ValidationError(
                f"Enter {unit} won for {event.game}. The winning score must be {target} in this round."
            )
