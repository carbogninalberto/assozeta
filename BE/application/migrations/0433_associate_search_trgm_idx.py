"""Trigram index for the member list search.

The Go member list (BE_GO/internal/repository/personas_reads.go,
personaSearchText) matches each search word against the upper-cased search
fields joined by U+001F; this GIN pg_trgm index serves that LIKE, so a search
no longer evaluates ~30 UPPER(...) LIKE terms on every member. The date fields
are left out: their text depends on DateStyle, so they cannot be indexed. The
expression must stay identical to personaSearchText.

pg_trgm ships with PostgreSQL (contrib, in the postgres:16-alpine image). If the
database role cannot create it, the index is skipped and search stays correct,
only slower.
"""
from django.db import migrations


CREATE_INDEX = r"""DO $$
BEGIN
    BEGIN
        CREATE EXTENSION IF NOT EXISTS pg_trgm;
    EXCEPTION WHEN insufficient_privilege OR undefined_file OR feature_not_supported THEN
        RAISE WARNING 'pg_trgm is not available (%%): member search runs without associate_search_trgm_idx', SQLERRM;
        RETURN;
    END;
    CREATE INDEX IF NOT EXISTS associate_search_trgm_idx ON application_associate USING gin ((UPPER(
        COALESCE(associate_id::text, '')
        || E'\x1f' || COALESCE(picture_path::text, '')
        || E'\x1f' || COALESCE(first_name::text, '')
        || E'\x1f' || COALESCE(last_name::text, '')
        || E'\x1f' || COALESCE(sex::text, '')
        || E'\x1f' || COALESCE(tax_code::text, '')
        || E'\x1f' || COALESCE(born_city::text, '')
        || E'\x1f' || COALESCE(address_city::text, '')
        || E'\x1f' || COALESCE(address::text, '')
        || E'\x1f' || COALESCE(address_cap::text, '')
        || E'\x1f' || COALESCE(nationality::text, '')
        || E'\x1f' || COALESCE(nationality_residence::text, '')
        || E'\x1f' || COALESCE(email::text, '')
        || E'\x1f' || COALESCE(phone::text, '')
        || E'\x1f' || COALESCE(phone_2::text, '')
        || E'\x1f' || COALESCE(phone_3::text, '')
        || E'\x1f' || COALESCE(phone_4::text, '')
        || E'\x1f' || COALESCE(phone_label::text, '')
        || E'\x1f' || COALESCE(phone_2_label::text, '')
        || E'\x1f' || COALESCE(phone_3_label::text, '')
        || E'\x1f' || COALESCE(phone_4_label::text, '')
        || E'\x1f' || COALESCE(is_minor::text, '')
        || E'\x1f' || COALESCE(disabled::text, '')
        || E'\x1f' || COALESCE(draft::text, '')
        || E'\x1f' || COALESCE(deleted::text, '')
        || E'\x1f' || COALESCE(family_role::text, '')
        || E'\x1f' || COALESCE(id_number::text, '')
        || E'\x1f' || COALESCE(migrated::text, '')
        || E'\x1f' || COALESCE(notes::text, '')
    )) gin_trgm_ops);
END
$$;"""


def create_associate_search_index(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute(CREATE_INDEX)


def drop_associate_search_index(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('DROP INDEX IF EXISTS associate_search_trgm_idx;')


class Migration(migrations.Migration):

    dependencies = [
        ('application', '0432_moduleresponses_attachment_token_hash'),
    ]

    operations = [
        migrations.RunPython(create_associate_search_index, drop_associate_search_index),
    ]
