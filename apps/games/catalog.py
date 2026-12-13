"""Local display thumbnails. Each key maps to its publisher's source page and CDN."""
SOURCES = {
    "valorant": (
        "https://playvalorant.com/en-us/media/",
        "https://cmsassets.rgpub.io/sanity/images/dsfx7636/news_live/41a9316861671756f6f2bdedcde60f99e37de0d4-3840x2160.jpg?w=960",
    ),
    "league-of-legends": (
        "https://www.leagueoflegends.com/en-us/",
        "https://cmsassets.rgpub.io/sanity/images/dsfx7636/news/565197caf987af4e4da307df6e2b235a28714736-837x469.jpg",
    ),
    "ea-sports-fc": (
        "https://www.ea.com/games/ea-sports-fc/fc-26",
        "https://drop-assets.ea.com/images/3eEHjjY2wGQ5tSWAaF37cL/b03bdcaa03bdba60d2b1b52d91bedbbe/fc26-twg-featured-image-16x9.jpg",
    ),
    "counter-strike-2": (
        "https://www.counter-strike.net/cs2",
        "https://cdn.fastly.steamstatic.com/apps/csgo/images/csgo_react/social/cs2.jpg",
    ),
    "tekken-8": (
        "https://www.bandainamcoent.com/games/tekken-8",
        "https://us-east-1-bandai.graphassets.com/AXzioIclSWilEjFtsMJPwz/pFvhGKDxTsuD7fxG47rX",
    ),
    "rocket-league": (
        "https://www.rocketleague.com/en/",
        "https://cms-assets.unrealengine.com/cmkr1i7c9047e07n0es5291ez/resize=fit:clip,height:720,width:1280/quality=value:50/output=format:webp/cmvhbl2104rpn07mqzdrquwbe",
    ),
}

TITLES = [
    ("VALORANT", "tactical", "pc", 5, "Build a five-player roster and compete round by round."),
    ("Rocket League", "sports", "cross", 3, "Bring a trio to the pitch for fast-paced car football."),
    ("League of Legends", "moba", "pc", 5, "Coordinate five roles and compete on Summoner’s Rift."),
    ("EA SPORTS FC", "sports", "console", 1, "Represent your club in a head-to-head football bracket."),
    ("Counter-Strike 2", "tactical", "pc", 5, "Put your teamwork and timing to the test across competitive maps."),
    ("TEKKEN 8", "fighting", "cross", 1, "Enter a solo roster and compete in one-on-one sets."),
]
