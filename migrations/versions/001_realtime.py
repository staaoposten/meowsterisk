from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
        CREATE TABLE members (
            id bigint PRIMARY KEY CHECK (id > 0),
            name text NOT NULL DEFAULT '',
            lang text NOT NULL DEFAULT 'en' CHECK (lang IN ('en','ru')),
            hidden boolean NOT NULL DEFAULT false,
            notify boolean NOT NULL DEFAULT false,
            blocked boolean NOT NULL DEFAULT false
        )
    """)
    op.execute("""
        CREATE TABLE invitations (
            token_hash text PRIMARY KEY,
            expires timestamptz NOT NULL DEFAULT now() + interval '24 hours'
        )
    """)
    op.execute("""
        CREATE TABLE extensions (
            number varchar(4) PRIMARY KEY CHECK (number ~ '^[2-8][0-9]{3}$'),
            owner bigint NOT NULL REFERENCES members,
            digest varchar(36) NOT NULL
        )
    """)
    op.execute("CREATE INDEX extensions_owner ON extensions (owner)")
    op.execute("""
        CREATE TABLE transport (
            singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
            udp boolean NOT NULL DEFAULT false
        )
    """)
    op.execute("INSERT INTO transport DEFAULT VALUES")
    op.execute("""
        CREATE VIEW ps_endpoints AS
        SELECT number AS id, number AS auth, number AS aors,
               'internal'::varchar AS context, 'messages'::varchar AS message_context,
               'all'::varchar AS disallow, 'g722,ulaw,alaw'::varchar AS allow,
               'no'::varchar AS direct_media, 'yes'::varchar AS rewrite_contact,
               'yes'::varchar AS force_rport, 'yes'::varchar AS rtp_symmetric,
               'no'::varchar AS allow_transfer, 'no'::varchar AS allow_subscribe,
               20 AS rtp_keepalive, 90 AS rtp_timeout,
               CASE WHEN udp THEN 'no' ELSE 'sdes' END::varchar AS media_encryption
        FROM extensions CROSS JOIN transport
    """)
    op.execute("""
        CREATE VIEW ps_auths AS
        SELECT number AS id, number AS username, 'digest'::varchar AS auth_type,
               'meowsterisk'::varchar AS realm, digest AS password_digest
        FROM extensions
    """)
    op.execute("""
        CREATE VIEW ps_aors AS
        SELECT number AS id, 3 AS max_contacts, 'yes'::varchar AS remove_existing,
               30 AS qualify_frequency, 300 AS default_expiration, 600 AS maximum_expiration
        FROM extensions
    """)
    op.execute("""
        CREATE TABLE ps_contacts (
            id varchar(255) PRIMARY KEY, uri varchar(1024), path varchar(1024),
            expiration_time bigint, qualify_frequency integer, qualify_timeout double precision,
            qualify_2xx_only varchar(5), authenticate_qualify varchar(5),
            outbound_proxy varchar(512), user_agent varchar(512),
            endpoint varchar(4) REFERENCES extensions ON DELETE CASCADE,
            reg_server varchar(255), via_addr varchar(255), via_port integer,
            call_id varchar(512), prune_on_boot varchar(5)
        )
    """)
    op.execute("CREATE INDEX contacts_endpoint ON ps_contacts (endpoint)")
    op.execute("""
        DO $$ BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='pbx') THEN
                CREATE ROLE pbx LOGIN;
            END IF;
        END $$
    """)
    op.execute("GRANT SELECT ON ps_endpoints, ps_auths, ps_aors TO pbx")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ps_contacts TO pbx")


def downgrade():
    op.execute("DROP VIEW ps_endpoints, ps_auths, ps_aors")
    op.execute("DROP TABLE ps_contacts, transport, extensions, invitations, members")
