"""Un site de production ne porte que de vraies informations : les textes d'exemple (messages de nutrition, conseils
par filière) qu'une installation plus ancienne y a chargés en sont retirés, s'ils sont restés tels que chargés.
Le site de démonstration garde les siens."""
from django.conf import settings
from django.db import migrations


def remove_examples(apps, schema_editor):
    if settings.DEMO_MODE:
        return
    from sbcc import reference

    reference.remove_untouched_examples(apps.get_model("sbcc", "SbccMessage"), apps.get_model("sbcc", "CropAdvice"))


class Migration(migrations.Migration):

    dependencies = [
        ("sbcc", "0005_libelles_neutres"),
    ]

    operations = [
        migrations.RunPython(remove_examples, migrations.RunPython.noop),
    ]
