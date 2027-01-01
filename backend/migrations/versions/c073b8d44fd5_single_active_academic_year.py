"""single active academic year

Revision ID: c073b8d44fd5
Revises: 3af232e699ca
Create Date: 2027-01-02 00:29:48.113916

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c073b8d44fd5'
down_revision: Union[str, Sequence[str], None] = '3af232e699ca'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # If earlier dev data left several active years, keep the newest one active.
    op.execute("""
        UPDATE academic_years SET is_active = false
        WHERE is_active = true
          AND id <> (SELECT id FROM academic_years WHERE is_active = true ORDER BY id DESC LIMIT 1)
    """)
    op.create_index('uq_one_active_academic_year', 'academic_years', ['id'],
                    unique=True, postgresql_where=sa.text('is_active = true'))
    op.create_check_constraint('ck_academic_year_dates', 'academic_years', 'end_date > start_date')


def downgrade() -> None:
    op.drop_constraint('ck_academic_year_dates', 'academic_years', type_='check')
    op.drop_index('uq_one_active_academic_year', table_name='academic_years')
