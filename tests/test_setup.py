import os
import pty
import select
import shutil
import subprocess
import termios
from pathlib import Path

import pytest


def test_setup(tmp_path):
    for path in ("setup.sh", ".env.example", "scripts"):
        if Path(path).is_dir():
            (tmp_path / path).mkdir()
        else:
            shutil.copy(path, tmp_path)
    shutil.copy("scripts/validate.awk", tmp_path / "scripts")
    result = subprocess.run(
        ["./setup.sh", "--configure"],
        check=False,
        cwd=tmp_path,
        input="10.1.2.3\n123,456\n123:test\nudp\n",
        text=True,
        capture_output=True,
        env={"PATH": os.environ["PATH"]},
    )
    assert result.returncode == 0
    assert "[]" not in result.stderr
    assert "123456789,987654321" in result.stderr
    assert "123:test" not in result.stderr + result.stdout
    env = tmp_path / ".env"
    first = env.read_text()
    assert "ADMIN_TELEGRAM_IDS=123,456\n" in first
    assert "BOT_TOKEN=123:test\n" in first
    assert "SIP_PORT=5060" in first
    assert env.stat().st_mode & 0o077 == 0
    subprocess.run(["./setup.sh", "--configure"], cwd=tmp_path, check=True)
    assert env.read_text() == first
    for bad in ("SIP_PORT=5", "UNKNOWN=1", "BAD=$(touch unsafe)"):
        env.write_text(first + bad + "\n")
        assert subprocess.call(["./setup.sh", "--configure"], cwd=tmp_path)
        assert not (tmp_path / "unsafe").exists()


@pytest.mark.parametrize("finish", ["submit", "interrupt", "eof"])
def test_hidden_token(tmp_path, finish):
    for name in ("setup.sh", ".env.example"):
        shutil.copy(name, tmp_path)
    shutil.copytree("scripts", tmp_path / "scripts")
    master, slave = pty.openpty()
    original = termios.tcgetattr(slave)

    def read_until(prompt):
        output = b""
        while prompt not in output:
            assert select.select([master], [], [], 5)[0], output
            output += os.read(master, 4096)
        return output

    proc = subprocess.Popen(
        ["./setup.sh", "--configure"],
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"]},
        stdin=slave,
        stdout=slave,
        stderr=slave,
    )
    try:
        os.write(master, b"pbx.test\n123456789\n")
        read_until(b"Telegram bot token (input hidden): ")
        assert not termios.tcgetattr(slave)[3] & termios.ECHO
        if finish == "submit":
            os.write(master, b"123:secret\n")
            assert b"123:secret" not in read_until(b"[tls]: ")
            assert termios.tcgetattr(slave) == original
            os.write(master, b"\n\n")
            assert proc.wait(timeout=5) == 0
            settings = (tmp_path / ".env").read_text()
            assert "BOT_TOKEN=123:secret\n" in settings
            assert "SIP_MODE=tls\n" in settings
        else:
            if finish == "interrupt":
                proc.terminate()
            else:
                os.write(master, b"\x04")
            assert proc.wait(timeout=5) != 0
            assert not (tmp_path / ".env").exists()
        assert termios.tcgetattr(slave) == original
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(slave)
        os.close(master)


def test_self_signed(tmp_path):
    certs = tmp_path / ".env.d/certs"
    (tmp_path / ".env").write_text("CERT_MODE=self\nSIP_MODE=tls\nSIP_HOST=127.0.0.1\n")
    script = Path("scripts/certificates").resolve()
    subprocess.run([script], cwd=tmp_path, check=True)
    key = (certs / "privkey.pem").read_bytes()
    subprocess.run([script], cwd=tmp_path, check=True)
    assert (certs / "privkey.pem").read_bytes() == key
    subprocess.run(
        [
            "openssl",
            "x509",
            "-in",
            certs / "fullchain.pem",
            "-checkip",
            "127.0.0.1",
            "-noout",
        ],
        check=True,
    )


def test_unattended(tmp_path):
    for name in ("setup.sh", ".env.example"):
        shutil.copy(name, tmp_path)
    shutil.copytree("scripts", tmp_path / "scripts")
    fake = tmp_path / "fake"
    fake.mkdir()
    for name in (
        "make",
        "docker",
        "systemctl",
        "rc-service",
        "rc-update",
        "sudo",
        "doas",
    ):
        tool = fake / name
        tool.write_text("#!/bin/sh\nexit 0\n")
        tool.chmod(0o755)
    doctor = tmp_path / "scripts/doctor"
    doctor.write_text("#!/bin/sh\nexit 0\n")
    env = {
        "PATH": str(fake) + ":" + os.environ["PATH"],
        "SIP_HOST": "pbx.test",
        "BOT_TOKEN": "1:token",
        "ADMIN_TELEGRAM_IDS": "1",
    }
    for i in range(2):
        subprocess.run(
            ["./setup.sh", "--non-interactive"], cwd=tmp_path, env=env, check=True
        )
        settings = (tmp_path / ".env").read_text()
        if not i:
            original = settings
        assert settings == original
        assert "SIP_MODE=tls" in settings


def test_repeat_http_uses_running_validator(tmp_path):
    (tmp_path / ".env").write_text(
        "CERT_MODE=http\nSIP_MODE=tls\nSIP_HOST=pbx.test\nCERT_EMAIL=ops@pbx.test\n"
    )
    (tmp_path / "scripts").mkdir()
    compose = tmp_path / "scripts/compose"
    compose.write_text(
        '#!/bin/sh\necho "$@" >> commands\nif [ "$1" = ps ] && [ -f running ]; then echo certbot; fi\n'
    )
    compose.chmod(0o755)
    script = Path("scripts/certificates").resolve()
    subprocess.run([script], cwd=tmp_path, check=True)
    (tmp_path / "running").touch()
    subprocess.run([script], cwd=tmp_path, check=True)
    log = (tmp_path / "commands").read_text()
    assert log.count("run --rm --service-ports") == 1
    assert "exec -T" in log


def test_mismatched_certificate(tmp_path):
    (tmp_path / ".env").write_text("CERT_MODE=self\nSIP_MODE=tls\nSIP_HOST=pbx.test\n")
    script = Path("scripts/certificates").resolve()
    subprocess.run([script], cwd=tmp_path, check=True)
    key = tmp_path / ".env.d/certs/privkey.pem"
    subprocess.run(
        [
            "openssl",
            "genpkey",
            "-algorithm",
            "EC",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-out",
            key,
        ],
        check=True,
    )
    result = subprocess.run([script], cwd=tmp_path, capture_output=True, check=False)
    assert result.returncode != 0
    assert b"do not match" in result.stderr
