from django import template
from django.templatetags.static import static

register = template.Library()


@register.inclusion_tag("arena/share.html", takes_context=True)
def share_card(context, kind="home"):
    request = context.get("request")
    if not request:
        return {}
    title = "GameArena | Esports"
    description = "Find a team, enter a tournament and follow the standings."
    image = static("images/gamearena-logo.png")
    game = context.get("game")
    if kind == "event":
        event = context["event"]
        game = event.game
        title = f"{event.display_title} | GameArena"
        label = "Virtual prize pool" if event.season_key else "Prize pool"
        description = f"{game} · {label} {event.prize_pool:,.2f} SAR"
    elif kind == "team":
        team = context["team"]
        title = f"{team.name} | GameArena"
        description = f"Meet the roster and follow {team.name}."
    elif kind == "player" and context["card"].public and not context.get("preview"):
        title = f'{context["title"]} | GameArena'
        description = f'{context["card"].wins} wins · View player achievements.'
        image = static(f'accounts/avatars/{context["card"].user.profile.avatar_logo or "default"}.png')
    elif kind == "game":
        title = f"{game} | GameArena"
        description = f"Explore {game} teams, players and tournaments."
    elif kind == "leaderboard":
        title = "Leaderboard | GameArena"
        description = "See which players and teams lead the standings."
    if kind in ("game", "event", "team") and game and game.art:
        image = static(game.art)
    return {"title": title, "description": description,
            "image": request.build_absolute_uri(image),
            "canonical": request.build_absolute_uri(request.path)}
