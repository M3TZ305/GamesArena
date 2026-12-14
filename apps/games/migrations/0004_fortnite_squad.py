from django.db import migrations


def add_squad(apps, schema_editor):
    db = schema_editor.connection.alias
    games = apps.get_model("games", "Game").objects.using(db).filter(slug="fortnite")
    for game in games:
        apps.get_model("games", "GameMode").objects.using(db).get_or_create(
            game_id=game.pk, team_size=4, defaults={"name": "Squad"}
        )
    games.filter(description="Find your Duo partner and enter competitions as a pair.").update(
        description="Compete as a Duo or bring a four-player Squad."
    )


class Migration(migrations.Migration):
    dependencies = [("games", "0003_alter_game_category_gamemode_gamerole_and_more")]
    operations = [migrations.RunPython(add_squad, migrations.RunPython.noop)]
