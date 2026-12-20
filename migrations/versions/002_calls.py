from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""
        CREATE TABLE calls (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            started timestamptz NOT NULL DEFAULT now(),
            src varchar(4) NOT NULL, dst varchar(4) NOT NULL,
            caller bigint NOT NULL, recipient bigint NOT NULL,
            result varchar(32), pending boolean NOT NULL
        )
    """)
    op.execute("CREATE INDEX calls_started ON calls(started)")
    op.execute("""
        CREATE FUNCTION begin_call(a text,b text) RETURNS bigint LANGUAGE sql
        SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
            INSERT INTO calls(src,dst,caller,recipient,pending)
            SELECT a,b,x.owner,y.owner,m.notify FROM extensions x,extensions y,members m
            WHERE x.number=a AND y.number=b AND m.id=y.owner RETURNING id
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION begin_call FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION begin_call TO pbx")
    op.execute("GRANT UPDATE(result), SELECT(id) ON calls TO pbx")


def downgrade():
    op.execute("DROP FUNCTION begin_call")
    op.execute("DROP TABLE calls")
