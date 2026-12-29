"""Database primitives: citext field, immutability guards, trigger helpers."""
from __future__ import annotations

from django.db import models
from django.db.migrations import RunSQL


class CIText(models.CharField):
    """Case-insensitive text. Requires the citext extension (core.0001).

    Django removed contrib.postgres.CICharField in 4.2; this is the
    supported replacement pattern.
    """

    def db_type(self, connection) -> str:
        if connection.vendor == "postgresql":
            return "citext"
        return super().db_type(connection)


SET_UPDATED_AT_FN = """
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


def updated_at_trigger(table: str) -> list[RunSQL]:
    """Attach DB-maintained updated_at (Doc 02 §1.3)."""
    name = f"trg_{table}_updated_at"
    return [
        RunSQL(
            f'CREATE TRIGGER {name} BEFORE UPDATE ON "{table}" '
            f"FOR EACH ROW EXECUTE FUNCTION set_updated_at();",
            f'DROP TRIGGER IF EXISTS {name} ON "{table}";',
        )
    ]


def immutable_table(table: str, allow_update: bool = False) -> list[RunSQL]:
    """Reject UPDATE/DELETE at the database level (Doc 02 §6, layer 1).

    Used for audit_logs, workflow_transitions, submission_versions, ...
    """
    fn = f"forbid_mutation_{table}"
    ops = "UPDATE OR DELETE" if not allow_update else "DELETE"
    return [
        RunSQL(
            f"""
            CREATE OR REPLACE FUNCTION {fn}() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION '{table} is append-only (% denied)', TG_OP
                    USING ERRCODE = 'check_violation';
            END;
            $$ LANGUAGE plpgsql;

            CREATE TRIGGER trg_{table}_immutable
            BEFORE {ops} ON "{table}"
            FOR EACH ROW EXECUTE FUNCTION {fn}();
            """,
            f'DROP TRIGGER IF EXISTS trg_{table}_immutable ON "{table}";'
            f"DROP FUNCTION IF EXISTS {fn}();",
        )
    ]
