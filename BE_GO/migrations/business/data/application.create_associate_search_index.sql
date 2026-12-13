DO $$
BEGIN
    BEGIN
        CREATE EXTENSION IF NOT EXISTS pg_trgm;
    EXCEPTION WHEN insufficient_privilege OR undefined_file OR feature_not_supported THEN
        RAISE WARNING 'pg_trgm is not available (%): member search runs without associate_search_trgm_idx', SQLERRM;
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
$$;
