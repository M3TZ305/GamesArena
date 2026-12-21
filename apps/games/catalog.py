"""Local display thumbnails. Each key maps to its publisher's source page and CDN."""
# Additional Steam layers used in games/art.html (page_bg_raw is served as PNG):
# https://cdn.akamai.steamstatic.com/steam/apps/2357570/page_bg_raw.jpg
# https://cdn.akamai.steamstatic.com/steam/apps/2357570/logo_2x.png
SOURCES = {
    "fortnite": ("https://www.fortnite.com/@epic/battle-royale", "https://store-images.s-microsoft.com/image/apps.19170.70702278257994163.557d3957-ee83-46b3-8b3d-29aed65fd4dc.afe14f18-9925-4a69-937d-58061db6a014"),
    "overwatch": ("https://overwatch.blizzard.com/", "https://cdn.akamai.steamstatic.com/steam/apps/2357570/capsule_616x353.jpg"),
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
        "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/3405690/7a4a2467300194840eb2116c2126c2d2422b4e12/capsule_616x353.jpg?t=1789751159",
    ),
    "counter-strike-2": (
        "https://www.counter-strike.net/cs2",
        "https://cdn.akamai.steamstatic.com/steam/apps/730/capsule_616x353.jpg",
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
    ("League of Legends", "moba", "pc", 5, "Coordinate five roles and compete on Summonerâ€™s Rift."),
    ("EA SPORTS FC", "sports", "console", 1, "Represent your club in a head-to-head football bracket."),
    ("Counter-Strike 2", "tactical", "pc", 5, "Put your teamwork and timing to the test across competitive maps."),
    ("TEKKEN 8", "fighting", "cross", 1, "Enter a solo roster and compete in one-on-one sets."),
]

TITLES += [
    ("Fortnite", "battle", "cross", 2, "Compete as a Duo or bring a four-player Squad."),
    ("Overwatch", "hero", "cross", 5, "Build your lineup across Tank, Damage and Support roles."),
]

# The About tab pairs a short introduction with a gameplay example.
GAME_ABOUT = {
    "valorant": (
        "VALORANT is a tactical shooter where each player picks an Agent with unique abilities. "
        "Attackers try to plant the Spike at a site, while defenders try to stop the plant or defuse it.",
        "A site takeover can start with a scouting ability to reveal defenders. Smoke cuts off their sightlines "
        "while a teammate plants the Spike. The attackers then have to protect it until it detonates.",
    ),
    "rocket-league": (
        "Rocket League puts rocket-powered cars on a football pitch. Players drive up walls, jump and fly "
        "through the air to send an oversized ball into the opposing goal.",
        "Boost is limited, so every aerial comes with a choice. In a team match, one player can challenge "
        "the ball while another rotates back to cover a counterattack. A tied game ends with the next goal in overtime.",
    ),
    "league-of-legends": (
        "League of Legends is a team strategy game played on Summoner's Rift. Each player controls a champion "
        "and works with four teammates to destroy the enemy Nexus.",
        "Champions earn gold and experience in three lanes and the jungle. Taking Baron Nashor can help "
        "a team push its minions past enemy turrets and open a route into the opposing base.",
    ),
    "ea-sports-fc": (
        "EA SPORTS FC is a football simulation where you control a club on the pitch. Choose a formation, "
        "build attacks through passing and switch defenders to close down space.",
        "In 1v1, you control the whole side by switching between players. In 2v2, a teammate can make "
        "a run behind the defence while you time the through ball. The team with more goals wins.",
    ),
    "counter-strike-2": (
        "Counter-Strike 2 is a round-based tactical shooter. On bomb defusal maps, one side tries to plant "
        "the bomb at one of two sites while the other defends them. The teams switch sides at halftime.",
        "Money carries over between rounds. A team short on cash can save for rifles and grenades in the next "
        "round, then use smoke and flashbangs to cross an exposed entrance together.",
    ),
    "tekken-8": (
        "TEKKEN 8 is a one-on-one fighting game set in a 3D arena. Each fighter has a distinct move set, "
        "and players can sidestep attacks, block strings and punish missed strikes.",
        "Each fighter can activate Heat once per round to put pressure on a guarding opponent. "
        "Win the round by knocking out your opponent or having more health when the timer expires.",
    ),
    "fortnite": (
        "In Fortnite Battle Royale, teams land on an island, search for weapons and shields, and fight "
        "to be the last team standing as the Storm closes in.",
        "Duos and Squads share supplies and revive downed teammates. In Battle Royale, players can build "
        "cover on the move. In Zero Build, terrain and existing structures become vital on the way to the next safe zone.",
    ),
    "overwatch": (
        "Overwatch is a team shooter where heroes combine weapons, movement skills and ultimate abilities "
        "to fight over map objectives. Tanks create space, Damage heroes secure eliminations and Supports keep allies in the fight.",
        "On Escort maps, attackers move a payload by staying near it while defenders try to stall it. "
        "On Control maps, teams fight to hold a single point until their progress reaches 100%.",
    ),
}

MODES = {
    "fortnite": {2: "Duo", 4: "Squad"},
    "overwatch": {5: "5v5", 6: "6v6"},
    "rocket-league": {1: "1v1", 2: "2v2", 3: "3v3"},
    "ea-sports-fc": {1: "1v1", 2: "2v2"},
}
ROLES = {
    "fortnite": ["IGL", "Fragger", "Support", "Flex"],
    "overwatch": ["Tank", "Damage", "Support"],
    "valorant": ["Duelist", "Controller", "Initiator", "Sentinel"],
    "league-of-legends": ["Top", "Jungle", "Mid", "ADC", "Support"],
    "rocket-league": ["Striker", "Defender", "Flex"],
    "ea-sports-fc": ["Attack", "Defense", "Flex"],
    "counter-strike-2": ["IGL", "AWPer", "Entry", "Support", "Lurker", "Flex"],
    "tekken-8": ["Solo"],
}

# Exports with the same composition can be selected by the browser's srcset.
ART_VARIANTS = {
    "games/art/valorant.jpeg": (960, "games/art/valorant-hd.jpeg", 1920),
    "games/art/rocket-league.webp": (1280, "games/art/rocket-league-hd.webp", 1920),
    "games/art/ea-sports-fc.jpeg": (616, "games/art/ea-sports-fc-hd.jpeg", 1232),
}
