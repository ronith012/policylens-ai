"""switch login identifier from phone to email

Revision ID: 27d024e9ce18
Revises: 3aa1836a9d9d
Create Date: 2026-11-12 20:43:22.007430

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '27d024e9ce18'
down_revision: Union[str, Sequence[str], None] = '3aa1836a9d9d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # otp_challenge rows are short-lived session data (consumed or long
    # expired) — backfilling from the old phone_number value is enough,
    # nothing re-matches against it.
    op.add_column('otp_challenge', sa.Column('email', sa.String(), nullable=True))
    op.execute("UPDATE otp_challenge SET email = phone_number")
    op.alter_column('otp_challenge', 'email', existing_type=sa.String(), nullable=False)
    op.drop_index(op.f('ix_otp_challenge_phone_number'), table_name='otp_challenge')
    op.create_index(op.f('ix_otp_challenge_email'), 'otp_challenge', ['email'], unique=False)
    op.drop_column('otp_challenge', 'phone_number')

    # Dev/test users created before email existed have none — give them a
    # clearly-fake placeholder rather than failing the NOT NULL below.
    # Nobody logs in with these; they're pre-pivot test data.
    op.execute(
        "UPDATE users SET email = phone_number || '@phone.placeholder.policylens.local' WHERE email IS NULL"
    )
    op.alter_column('users', 'email',
               existing_type=sa.VARCHAR(),
               nullable=False)
    op.alter_column('users', 'phone_number',
               existing_type=sa.VARCHAR(),
               nullable=True)
    op.drop_index(op.f('ix_users_phone_number'), table_name='users')
    op.drop_constraint(op.f('users_email_key'), 'users', type_='unique')
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_unique_constraint('users_phone_number_key', 'users', ['phone_number'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('users_phone_number_key', 'users', type_='unique')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.create_unique_constraint(op.f('users_email_key'), 'users', ['email'], postgresql_nulls_not_distinct=False)
    op.create_index(op.f('ix_users_phone_number'), 'users', ['phone_number'], unique=True)
    op.alter_column('users', 'phone_number',
               existing_type=sa.VARCHAR(),
               nullable=False)
    op.alter_column('users', 'email',
               existing_type=sa.VARCHAR(),
               nullable=True)
    op.add_column('otp_challenge', sa.Column('phone_number', sa.VARCHAR(), autoincrement=False, nullable=True))
    op.execute("UPDATE otp_challenge SET phone_number = email")
    op.alter_column('otp_challenge', 'phone_number', existing_type=sa.VARCHAR(), nullable=False)
    op.drop_index(op.f('ix_otp_challenge_email'), table_name='otp_challenge')
    op.create_index(op.f('ix_otp_challenge_phone_number'), 'otp_challenge', ['phone_number'], unique=False)
    op.drop_column('otp_challenge', 'email')
