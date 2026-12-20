import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration


async def test_realtime(db):
    async with db.begin() as conn:
        await conn.execute(text("UPDATE transport SET udp=false"))
        await conn.execute(text("INSERT INTO members(id) VALUES(1)"))
        await conn.execute(text("INSERT INTO extensions VALUES ('2001',1,'test')"))
        await conn.execute(text("SET LOCAL ROLE pbx"))
        row = (
            await conn.execute(
                text("""
            SELECT username, max_contacts, media_encryption FROM ps_endpoints
            JOIN ps_auths USING(id) JOIN ps_aors USING(id)
        """)
            )
        ).one()
        assert tuple(row) == ("2001", 3, "sdes")
        await conn.execute(
            text("INSERT INTO ps_contacts(id,endpoint) VALUES ('a','2001')")
        )
        await conn.execute(text("RESET ROLE"))
        await conn.execute(text("DELETE FROM extensions"))
        assert not await conn.scalar(text("SELECT count(*) FROM ps_contacts"))
