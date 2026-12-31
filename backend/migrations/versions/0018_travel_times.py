"""A company's own addition to travel times, and one earlier result kept with each plan.

A plan whose last manual change failed was left invalid although its saved routes were untouched. Those
plans get the state of their saved routes back; marking one ready still validates it again.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0018_travel_times'
down_revision = '0017_safety_margin'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('organizations', sa.Column('travel_time_extra_percent', sa.Integer(), nullable=False, server_default='0'))
    op.create_check_constraint('ck_organizations_travel_time', 'organizations',
                               'travel_time_extra_percent BETWEEN 0 AND 100')
    op.add_column('plans', sa.Column('previous_result', postgresql.JSONB(none_as_null=True), nullable=True))
    op.execute("UPDATE plans SET validation = result->>'validation', result_stale = false "
               "WHERE active_job_id IS NULL AND result_stale AND result->>'validation' IN ('PASS', 'FAIL')")


def downgrade():
    op.drop_column('plans', 'previous_result')
    op.drop_constraint('ck_organizations_travel_time', 'organizations', type_='check')
    op.drop_column('organizations', 'travel_time_extra_percent')
