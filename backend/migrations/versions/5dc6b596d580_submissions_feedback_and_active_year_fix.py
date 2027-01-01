"""submissions feedback and active year fix

Revision ID: 5dc6b596d580
Revises: ab3a230bd8b1
Create Date: 2027-01-02 00:48:23.072879

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5dc6b596d580'
down_revision: Union[str, Sequence[str], None] = 'ab3a230bd8b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_one_active_academic_year")
    op.execute("""UPDATE academic_years SET is_active = false WHERE is_active
        AND id <> (SELECT max(id) FROM academic_years WHERE is_active)""")
    op.create_index('uq_one_active_academic_year', 'academic_years', ['is_active'],
                    unique=True, postgresql_where=sa.text('is_active = true'))
    op.create_unique_constraint('uq_feedback_submission', 'feedback', ['submission_id'])


def downgrade() -> None:
    op.drop_constraint('uq_feedback_submission', 'feedback', type_='unique')
