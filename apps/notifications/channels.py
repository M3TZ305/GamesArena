TOPICS = {
    "invite": ("Invitations", "Team and reserve invitations"),
    "join": ("Join requests", "Player applications to your team"),
    "team": ("Teams", "Roster and captain updates"),
    "tournament": ("Tournaments", "Entries, schedule changes and announcements"),
    "reminder": ("Reminders", "Start times, check-in and waitlist offers"),
    "match": ("Matches", "Opponents, scores and disputes"),
    "achievement": ("Achievements", "New podium finishes and titles"),
    "friendly": ("Friendlies", "Challenges and responses"),
}


def enabled(pref, topic, channel):
    default = channel == "app" or topic not in {"achievement", "friendly"}
    if not pref:
        return default
    master = pref.in_app_enabled if channel == "app" else pref.email_enabled
    return master and pref.channels.get(topic, {}).get(channel, default)
