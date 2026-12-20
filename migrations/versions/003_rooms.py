from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""
        CREATE TABLE rooms (
            number varchar(4) PRIMARY KEY CHECK(number ~ '^1[0-9]{3}$'),
            owner bigint UNIQUE NOT NULL REFERENCES members,
            pin varchar(6) NOT NULL,
            capacity integer NOT NULL CHECK (capacity BETWEEN 2 AND 100),
            expires timestamptz NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE media (
            number varchar(4) REFERENCES extensions ON DELETE CASCADE,
            created timestamptz NOT NULL DEFAULT now(),
            rx integer NOT NULL, tx integer NOT NULL
        )
    """)
    op.execute("GRANT SELECT ON rooms TO pbx")
    op.execute("GRANT INSERT ON media TO pbx")


def downgrade():
    op.execute("DROP TABLE media, rooms")
