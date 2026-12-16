"""Recover only unambiguous creation events for next-season preregistrations."""
from django.db import migrations, models


def recover_preregistrations(apps, schema_editor):
    postgres = schema_editor.connection.vendor == 'postgresql'
    pk = 'sub.subscription_id::text' if postgres else 'sub.subscription_id'
    def audit_key(table):
        return f'{table}.object_pk' if postgres else f"replace({table}.object_pk, '-', '')"
    def season_match(field):
        recorded = f"entry.changes->'{field}'->>1" if postgres else f"json_extract(entry.changes, '$.{field}[1]')"
        day = f'sub.{field}::text' if postgres else f'sub.{field}'
        return f"{recorded} = {day} || ' 00:00:00+00:00'"

    created_day = "(sub.creation_date AT TIME ZONE 'UTC')::date" if postgres else 'date(sub.creation_date)'
    schema_editor.execute(f"""WITH creation AS (
    SELECT entry.object_pk, MIN(entry.timestamp) AS submitted_at
    FROM auditlog_logentry entry
    JOIN django_content_type ct ON ct.id = entry.content_type_id
    JOIN application_subscription sub ON {pk} = {audit_key('entry')}
    WHERE ct.app_label = 'application' AND ct.model = 'subscription'
      AND entry.action = 0 AND sub.preregistered_at IS NULL
    GROUP BY entry.object_pk
    HAVING COUNT(*) = 1
       AND MAX(CASE WHEN {season_match('start_date')} AND {season_match('end_date')}
                     AND {created_day} = sub.start_date AND entry.timestamp < sub.creation_date
                    THEN 1 ELSE 0 END) = 1
)
UPDATE application_subscription AS sub SET preregistered_at = creation.submitted_at
FROM creation WHERE {pk} = {audit_key('creation')}""")


class Migration(migrations.Migration):
    dependencies = [
        ('application', '0433_associate_search_trgm_idx'),
        ('auditlog', '0015_alter_logentry_changes'),
    ]
    operations = [
        migrations.AddField(
            model_name='subscription', name='preregistered_at',
            field=models.DateTimeField(null=True, editable=False),
        ),
        migrations.RunPython(recover_preregistrations, migrations.RunPython.noop),
    ]
