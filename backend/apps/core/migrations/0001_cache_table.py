"""Create the DatabaseCache table (throttle counters shared by all Gunicorn workers) as part of
`migrate`, so no separate `createcachetable` step is needed. A no-op for non-DB cache backends."""

from django.core.management import call_command
from django.db import migrations


def create_cache_table(apps, schema_editor):
    call_command("createcachetable", database=schema_editor.connection.alias, verbosity=0)


class Migration(migrations.Migration):
    dependencies: list = []

    operations = [migrations.RunPython(create_cache_table, migrations.RunPython.noop)]
