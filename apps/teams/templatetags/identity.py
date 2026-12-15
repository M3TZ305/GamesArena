from django import template

register = template.Library()
COLORS = ("aa89ff 99b7d6 35e3ea ff576f e6b94c 71dafa 649bff ff6243 "
          "b77cff fff34b ff9757 ff6091 4ed5ff ea5eab 4af1ce e4ff63 "
          "ffcd61 8d9dfd a6e45d 64dcec 97a6cb 82ff66 e8edf2 fb7957 "
          "51dda0 cda3ff f6b777 56b8ff e34d73 ff804a 72afff ff5950").split()
# Each path is drawn on the same 48-unit crest grid.
MARKS = [
    "M5 10h12l7 17 7-17h12L24 43z M21 7h7l-4 12z",
    "M3 9l19 7 2 6 2-6 19-7-8 15-8 3-5 14-5-14-8-3z",
    "M2 36l13-24 8 14-6 10 13-24 16 24H34l-4-8-5 8z",
    "M7 25L32 5l-6 14h16L15 44l7-19z",
    "M4 14l36-5-5 9-27 2zM7 24l31-3-6 8H12zM14 33h17l-7 9z",
    "M21 4h6v14l12-7 3 6-12 7 12 7-3 6-12-7v14h-6V30L9 37l-3-6 12-7-12-7 3-6 12 7z",
    "M4 6l20 12L44 6v11L24 30 4 17zM11 27l13 8 13-8-13 16z",
    "M4 7l14 8v6h12v-6l14-8-7 34-7-6v-7H18v7l-7 6z",
    "M35 7a19 19 0 1 0 6 26A17 17 0 0 1 35 7z M36 11l-8 14h11z",
    "M23 4h14L26 20h12L12 45l8-18H9z",
    "M5 9h38l-5 10h-9v18l-5 6-5-6V19h-9z",
    "M3 24h9l6-17 9 23 5-12 5 6h8v6H34l-1-2-7 16-8-20-2 6H3z",
    "M6 8h19l14 16-14 16H6l15-16z M32 8h8l7 16z",
    "M15 9h29L29 39H1zM21 17l-7 14h9l8-14z",
    "M3 39L24 6l21 33-21-15zM17 39l7-9 7 9z",
    "M3 40L16 8h9l5 15 6-15h10L33 40h-9l-6-15-6 15z",
    "M5 11l12 8 7-15 7 15 12-8-6 22H11z M12 36h24v5H12z",
    "M6 39V20a18 16 0 0 1 36 0v19l-9-6-9 10-9-10zM10 18l9 3v6zM38 18l-9 3v6z",
    "M10 5h22l9 10-9 12 9 15H29L16 22h12l3-8H19v27H9z",
    "M2 24Q24-7 46 24 24 55 2 24zM13 24a11 11 0 1 0 22 0 11 11 0 1 0-22 0M19 24l5-7 5 7-5 7z",
    "M5 30L24 4l19 26-19-12zM9 29l15 7 15-7-15 15z",
    "M3 8l21 8 21-8-9 21-7-7-5 21-5-21-7 7z",
    "M8 5h32v12H8zM8 20h32v9H8zM8 32h32v11H8z",
    "M6 24L22 5h13L20 24l15 19H22zM27 24l10-10h8L35 24l10 10h-8z",
    "M4 14l13 11 7-17 7 17 13-11-5 24H9zM17 32h14v3H17z",
    "M24 3L44 24 24 45 4 24zM24 13L14 24l10 11 10-11z",
    "M2 32Q15 11 44 15L25 29zM5 36l37-14-6 15z",
    "M4 39L23 6l21 33H32L23 22l-9 17zM19 40l5-9 5 9z",
    "M4 18L24 6l20 12zM6 22h36L29 42v-9H19v9zM13 25l8 1-2 4zM35 25l-8 1 2 4z",
    "M5 6l16 14-5 5zM43 6L27 20l5 5zM7 32l17-14 17 14-17 11z",
    "M8 7h10v14L32 7h12L27 24l17 17H31L18 28v13H8z",
    "M24 3Q43 18 39 31 34 44 24 44 7 43 7 26l11 7-3-19 9 6z",
]


@register.inclusion_tag("teams/mark.html")
def crest(index):
    n = (index - 1) % len(MARKS)
    return {"color": COLORS[n], "shape": MARKS[n]}


@register.inclusion_tag("teams/icon.html")
def portrait(index):
    return {"color": COLORS[index * 7 % 32], "visor": 5 + index % 6, "tilt": (index % 9 - 4) * 3,
            "ears": index % 2, "band": index % 3}



@register.simple_tag(takes_context=True)
def player_name(context, person, alias=""):
    """Use account branding only for the owner or a published card."""
    viewer = context.get("user")
    if person == viewer or getattr(getattr(person, "player_card", None), "public", False):
        name = getattr(getattr(person, "profile", None), "gaming_name", "")
        if name:
            return name
    return alias or person.username
