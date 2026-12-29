"""Extensions + shared functions. MUST run before accounts.0001 (citext columns).

Extensions are created here rather than in a Postgres init script so that the
TEST database gets them too — Django creates the test DB itself.
citext / btree_gist / pg_trgm / pgcrypto are trusted extensions on PG13+,
so the database owner can install them without superuser.
"""
from django.db import migrations

from apps.core.db import SET_UPDATED_AT_FN


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    run_before = [("accounts", "0001_initial")]

    operations = [
        migrations.RunSQL(
            "CREATE EXTENSION IF NOT EXISTS citext;",
            "DROP EXTENSION IF EXISTS citext;",
        ),
        migrations.RunSQL(
            "CREATE EXTENSION IF NOT EXISTS btree_gist;",
            "DROP EXTENSION IF EXISTS btree_gist;",
        ),
        migrations.RunSQL(
            "CREATE EXTENSION IF NOT EXISTS pg_trgm;",
            "DROP EXTENSION IF EXISTS pg_trgm;",
        ),
        migrations.RunSQL(
            "CREATE EXTENSION IF NOT EXISTS pgcrypto;",
            "DROP EXTENSION IF EXISTS pgcrypto;",
        ),
        migrations.RunSQL(SET_UPDATED_AT_FN, "DROP FUNCTION IF EXISTS set_updated_at();"),
    ]
