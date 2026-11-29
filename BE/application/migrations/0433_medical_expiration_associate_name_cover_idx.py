# Generated manually 2026-11-29
# Purpose: covering indexes for the medical certificate expiry statistics

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('application', '0432_moduleresponses_attachment_token_hash'),
    ]

    # The statistics join a few subscriptions to their certificate and
    # associate. Index-only probes let the planner pick a nested loop over
    # hashing every certificate and associate. Raw SQL, as 0419 did, keeps the
    # model sources (and the parity and manual evidence hashed from them)
    # unchanged.
    operations = [
        migrations.RunSQL(
            sql='CREATE INDEX IF NOT EXISTS medical_expiration_cover_idx '
                'ON application_medicalcertificate (medical_id) INCLUDE (expiration_date);',
            reverse_sql='DROP INDEX IF EXISTS medical_expiration_cover_idx;',
        ),
        migrations.RunSQL(
            sql='CREATE INDEX IF NOT EXISTS associate_name_cover_idx '
                'ON application_associate (associate_id) INCLUDE (first_name, last_name);',
            reverse_sql='DROP INDEX IF EXISTS associate_name_cover_idx;',
        ),
    ]
