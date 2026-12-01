import pytest
from django.db import connection


@pytest.mark.django_db
def test_member_search_trigram_index_is_installed():
    """The Go member list search (personaSearchText) is served by this index."""
    if connection.vendor != 'postgresql':
        pytest.skip('PostgreSQL only')
    with connection.cursor() as cursor:
        cursor.execute("SELECT indexdef FROM pg_indexes WHERE indexname = 'associate_search_trgm_idx'")
        row = cursor.fetchone()
    assert row is not None
    assert 'USING gin' in row[0] and 'gin_trgm_ops' in row[0]
