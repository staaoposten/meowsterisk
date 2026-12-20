import asyncio
import os
import secrets
import tempfile
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from bot.accounts import allocate

SCENARIO = Path(__file__).with_name("echo.xml").resolve()


async def call(path, number, password, i, scenario=SCENARIO):
    ip = os.getenv("SIPP_IP", "127.0.0.1")
    proc = await asyncio.create_subprocess_exec(
        "sipp",
        os.getenv("SIPP_TARGET", "127.0.0.1:5060"),
        "-sf",
        str(scenario),
        "-m",
        "1",
        "-timeout",
        "15s",
        "-timeout_error",
        "-nostdin",
        "-trace_err",
        "-key",
        "member",
        number,
        "-au",
        number,
        "-ap",
        password,
        "-i",
        ip,
        "-mi",
        ip,
        "-p",
        str(25000 + i),
        "-mp",
        str(26000 + 2 * i),
        "-cp",
        str(27000 + i),
        cwd=path,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode:
        raise RuntimeError(err.decode()[-800:])


async def register(path, members, password):
    users = Path(path, "users.csv")
    users.write_text(
        "SEQUENTIAL\n"
        + "".join(
            f"{n};[authentication username={n} password={password}]\n"
            for n in range(2000, 2000 + members)
        )
    )
    process = await asyncio.create_subprocess_exec(
        "sipp",
        os.getenv("SIPP_TARGET", "127.0.0.1:5060"),
        "-sf",
        str(SCENARIO.with_name("register.xml")),
        "-inf",
        str(users),
        "-m",
        str(members),
        "-r",
        "50",
        "-timeout",
        "40s",
        "-timeout_error",
        "-nostdin",
        "-i",
        os.getenv("SIPP_IP", "127.0.0.1"),
        "-p",
        "24999",
        "-trace_err",
        cwd=path,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await process.communicate()
    if process.returncode:
        raise RuntimeError(err.decode()[-900:])


async def paired_call(path, db, password):
    ip = os.getenv("SIPP_IP", "127.0.0.1")
    scenario = Path(path, "pair.xml")
    scenario.write_text(SCENARIO.read_text().replace("sip:600@", "sip:2001@"))
    peer = await asyncio.create_subprocess_exec(
        "sipp",
        "-trace_err",
        "-sf",
        str(SCENARIO.with_name("peer.xml")),
        "-i",
        ip,
        "-mi",
        ip,
        "-rtp_echo",
        "-p",
        "24999",
        "-mp",
        "28000",
        "-timeout",
        "20s",
        "-timeout_error",
        "-nostdin",
        cwd=path,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        # Exercise the OPTIONS-before-INVITE race and wait for the peer to listen.
        probe = await asyncio.create_subprocess_exec(
            "sipp",
            f"{ip}:24999",
            "-sf",
            str(SCENARIO.with_name("options.xml")),
            "-i",
            ip,
            "-p",
            "24998",
            "-cp",
            "27001",
            "-m",
            "1",
            "-timeout",
            "3s",
            "-timeout_error",
            "-nostdin",
            cwd=path,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, err = await probe.communicate()
        if probe.returncode:
            raise RuntimeError(f"Peer readiness failed: {err.decode()[-900:]}")
        await call(path, "2000", password, 0, scenario)
        _, err = await peer.communicate()
        if peer.returncode:
            raise RuntimeError(err.decode()[-900:])
    finally:
        if peer.returncode is None:
            peer.terminate()
            await peer.wait()
    async with db.connect() as conn:
        result = await conn.scalar(
            text(
                "SELECT result FROM calls WHERE src='2000' AND dst='2001' ORDER BY id DESC LIMIT 1"
            )
        )
        if result != "ANSWER":
            raise RuntimeError(f"Member call result: {result}")
    print("Member call answered and stored")


async def main():
    db = create_async_engine(os.environ["TEST_DATABASE_URL"])
    count = int(os.getenv("CALLS", "1"))
    if not 1 <= count <= 30:
        raise ValueError("CALLS must be 1..30")
    members = 500 if count == 30 else max(2, count)
    password = secrets.token_urlsafe(16)
    async with db.begin() as conn:
        if await conn.scalar(text("SELECT count(*) FROM members")):
            raise RuntimeError("Use an empty disposable test database")
        if not await conn.scalar(text("SELECT udp FROM transport")):
            raise RuntimeError("This scenario requires UDP compatibility mode")
        for i in range(members):
            await allocate(
                conn, i + 1, admin=True, number=str(2000 + i), password=password
            )
    try:
        with tempfile.TemporaryDirectory() as path:
            await register(path, members, password)
            async with db.connect() as conn:
                active = await conn.scalar(
                    text(
                        "SELECT count(DISTINCT endpoint) FROM ps_contacts WHERE expiration_time>extract(epoch FROM now())"
                    )
                )
                if active != members:
                    raise RuntimeError(f"Only {active}/{members} members registered")
            Path(path, "tone.raw").write_bytes(
                bytes([180, 170, 160, 150, 52, 42, 32, 22]) * 1000
            )
            if count == 1:
                await paired_call(path, db, password)
            results = await asyncio.gather(
                *(call(path, str(2000 + i), password, i) for i in range(count)),
                return_exceptions=True,
            )
            for result in results:
                if isinstance(result, Exception):
                    print(
                        next(Path(path).glob("*errors.log"), SCENARIO).read_text()[
                            -900:
                        ]
                    )
                    raise result
        await asyncio.sleep(1)
        async with db.connect() as conn:
            audio = await conn.scalar(
                text("SELECT count(DISTINCT number) FROM media WHERE rx>50 AND tx>50")
            )
            if audio != count:
                raise RuntimeError(f"Only {audio}/{count} calls returned RTP")
            print(
                f"{members} accounts, {count} simultaneous echo calls with two-way RTP"
            )
    finally:
        async with db.begin() as conn:
            await conn.execute(
                text("DELETE FROM extensions WHERE owner BETWEEN 1 AND :n"),
                {"n": members},
            )
            await conn.execute(
                text("DELETE FROM members WHERE id BETWEEN 1 AND :n"), {"n": members}
            )
        await db.dispose()


if __name__ == "__main__":
    asyncio.run(main())
