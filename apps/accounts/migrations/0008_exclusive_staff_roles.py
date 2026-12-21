from django.db import migrations


def remove_staff_player_membership(apps, schema_editor):
    db = schema_editor.connection.alias
    user = apps.get_model("accounts", "User")
    staff = user.objects.using(db).filter(groups__name__in=["Moderator", "Organizers"])
    user.groups.through.objects.using(db).filter(
        group__name="Player", user_id__in=staff.values("pk"),
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0007_profile_season_art")]
    operations = [migrations.RunPython(remove_staff_player_membership, migrations.RunPython.noop)]
