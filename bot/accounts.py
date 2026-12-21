import hashlib
import re
import secrets

from sqlalchemy import text


class Rejected(Exception):
    pass


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def credential(number, password=None):
    if password is None:
        password = secrets.token_urlsafe(18)
    if not re.fullmatch(r"[!-~]{12,64}", password):
        raise Rejected("password")
    value = f"{number}:meowsterisk:{password}".encode()
    return password, "MD5:" + hashlib.md5(value).hexdigest()


async def invite(conn):
    token = secrets.token_urlsafe(24)
    await conn.execute(
        text("INSERT INTO invitations(token_hash) VALUES (:token)"),
        {"token": token_hash(token)},
    )
    return token


def valid_number(number):
    return re.fullmatch("[2-8][0-9]{3}", number) is not None


async def allocate(conn, owner, *, admin=False, number=None, token=None, password=None):
    if number is not None and (not admin or not valid_number(number)):
        raise Rejected("number")
    args = {"owner": owner}
    await conn.execute(
        text("INSERT INTO members(id) VALUES (:owner) ON CONFLICT DO NOTHING"), args
    )
    if await conn.scalar(
        text("SELECT blocked FROM members WHERE id=:owner FOR UPDATE"), args
    ):
        raise Rejected("blocked")
    if not admin:
        if await conn.scalar(text("SELECT 1 FROM extensions WHERE owner=:owner"), args):
            raise Rejected("registered")
        if token is not None:
            used = await conn.scalar(
                text("""
                DELETE FROM invitations WHERE token_hash=:token AND expires>now() RETURNING true
                """),
                {"token": token_hash(token)},
            )
            if not used:
                raise Rejected("invite")
    if number is None:
        start = secrets.randbelow(7000)
        choices = (str(2000 + (start + i) % 7000) for i in range(7000))
    else:
        choices = [number]
    for candidate in choices:
        secret, digest = credential(candidate, password)
        if await conn.scalar(
            text("""
                INSERT INTO extensions(number,owner,digest) VALUES(:n,:owner,:digest)
                ON CONFLICT DO NOTHING RETURNING number
                """),
            dict(args, n=candidate, digest=digest),
        ):
            return candidate, secret
    raise Rejected("number")


async def reset(conn, owner, number, password=None):
    secret, digest = credential(number, password)
    args = {"n": number, "owner": owner, "digest": digest}
    if not await conn.scalar(
        text("""
        UPDATE extensions SET digest=:digest WHERE number=:n AND owner=:owner RETURNING number
    """),
        args,
    ):
        raise Rejected("number")
    await conn.execute(text("DELETE FROM ps_contacts WHERE endpoint=:n"), args)
    return number, secret


async def moderate(conn, command, value):
    if command == "revoke":
        if not await conn.scalar(
            text("DELETE FROM extensions WHERE number=:n RETURNING number"),
            {"n": value},
        ):
            raise Rejected("number")
        return
    args = {"id": telegram_id(value), "blocked": command == "block"}
    await conn.execute(
        text("""
        INSERT INTO members(id,blocked) VALUES(:id,:blocked)
        ON CONFLICT(id) DO UPDATE SET blocked=excluded.blocked
    """),
        args,
    )
    if args["blocked"]:
        await conn.execute(text("DELETE FROM extensions WHERE owner=:id"), args)
        await conn.execute(text("DELETE FROM rooms WHERE owner=:id"), args)
        await conn.execute(
            text("UPDATE calls SET pending=false WHERE recipient=:id AND pending"), args
        )


def telegram_id(value):
    if not re.fullmatch("[1-9][0-9]{0,17}", value):
        raise Rejected("usage")
    return int(value)
