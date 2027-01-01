"""examiner names

Revision ID: 8a8816046c4b
Revises: 5dc6b596d580
Create Date: 2027-01-02 00:59:04.966306

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8a8816046c4b'
down_revision: Union[str, Sequence[str], None] = '5dc6b596d580'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for col in ("internal_examiner", "external_examiner"):
        op.execute(f"ALTER TABLE defenses DROP CONSTRAINT IF EXISTS defenses_{col}_fkey")
        op.execute(f"ALTER TABLE defenses ALTER COLUMN {col} TYPE varchar(100) USING {col}::text")
        op.execute(f"UPDATE defenses d SET {col} = u.full_name FROM users u WHERE d.{col} = u.id::text")


def downgrade() -> None:
    raise NotImplementedError("Examiner names cannot be turned back into account ids.")
