from django.db import migrations

SUFFIX = " (démo)"
RENAMED = {"PAM, super administrateur": "Super administrateur"}


def drop_demo_suffix(apps, schema_editor):
    """Les noms affichés des comptes ne disent plus « (démo) », et aucun ne met une agence en avant."""
    UserProfile = apps.get_model("core", "UserProfile")
    for profile in UserProfile.objects.filter(display_name__endswith=SUFFIX):
        name = profile.display_name[: -len(SUFFIX)]
        profile.display_name = RENAMED.get(name, name)
        profile.save(update_fields=["display_name"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0010_libelles_neutres"),
    ]

    operations = [
        migrations.RunPython(drop_demo_suffix, migrations.RunPython.noop),
    ]
