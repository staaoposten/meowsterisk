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


@pytest.fixture
def installer(tmp_path):
    for name in ("setup.sh", "Makefile", ".env.example"):
        shutil.copy(name, tmp_path)
    shutil.copytree("scripts", tmp_path / "scripts")
    fake = tmp_path / "fake"
    fake.mkdir()
    for name in (
        "systemctl",
        "rc-service",
        "rc-update",
        "sudo",
        "doas",
    ):
        tool = fake / name
        tool.write_text("#!/bin/sh\nexit 0\n")
        tool.chmod(0o755)
    docker = fake / "docker"
    docker.write_text(
        '#!/bin/sh\necho "$@" >> commands\n'
        'if [ "$1" = image ]; then echo "linux/amd64 $REVISION ${BUILD:-legacy}"; fi\n'
        'if [ "$1" = load ]; then printf "Loaded image: meow-%s:$REVISION\\n" bot asterisk; fi\n'
        'case "$*" in *" pull") exit "${PULL_RESULT:-0}" ;; esac\n'
    )
    docker.chmod(0o755)
    git = fake / "git"
    git.write_text('#!/bin/sh\necho "$REVISION"\n')
    git.chmod(0o755)
    doctor = tmp_path / "scripts/doctor"
    doctor.write_text("#!/bin/sh\nexit 0\n")
    return {
        "PATH": str(fake) + ":" + os.environ["PATH"],
        "SIP_HOST": "pbx.test",
        "BOT_TOKEN": "1:token",
        "ADMIN_TELEGRAM_IDS": "1",
    }


def test_unattended(tmp_path, installer):
    for i in range(2):
        subprocess.run(
            ["./setup.sh", "--non-interactive"], cwd=tmp_path, env=installer, check=True
        )
        settings = (tmp_path / ".env").read_text()
        if not i:
            original = settings
        assert settings == original
        assert "SIP_MODE=tls" in settings
    assert "up -d --wait --build" in (tmp_path / "commands").read_text()


def test_prebuilt(tmp_path, installer):
    installer.update(REVISION="a" * 40, CERT_MODE="http", CERT_EMAIL="ops@pbx.test")
    subprocess.run(
        ["./setup.sh", "--prebuilt"],
        input=b"\n" * 5,
        cwd=tmp_path,
        env=installer,
        check=True,
    )
    pin = tmp_path / ".env.d/images.env"
    assert pin.read_text() == "MEOW_REVISION=" + "a" * 40 + "\n"
    log = tmp_path / "commands"
    commands = log.read_text()
    assert (
        "compose.prebuilt.yaml -f compose.http.yaml --profile certificates pull"
        in commands
    )
    assert "up -d --wait --no-build" in commands
    assert "--build" not in commands

    installer.update(REVISION="b" * 40, PULL_RESULT="1")
    log.write_text("")
    result = subprocess.run(
        ["make", "upgrade"], cwd=tmp_path, env=installer, check=False
    )
    assert result.returncode != 0
    assert " pull" in log.read_text()
    assert " up " not in log.read_text()
    assert pin.read_text() == "MEOW_REVISION=" + "a" * 40 + "\n"


@pytest.mark.parametrize("archive", [False, True])
def test_build_tags(tmp_path, installer, archive):
    revision = "a" * 40
    installer.update(REVISION=revision, BUILD="build-42")
    if archive:
        (tmp_path / "compose.prebuilt.yaml").touch()
        command = ["scripts/load-images", "images.tar.gz"]
        source = "meow"
    else:
        (tmp_path / ".env").touch()
        command = ["scripts/prebuilt"]
        source = "ghcr.io/staaoposten/meowsterisk"
    subprocess.run(command, cwd=tmp_path, env=installer, check=True)
    pin = tmp_path / ".env.d/images.env"
    assert pin.read_text().splitlines() == [
        f"MEOW_REVISION={revision}",
        "MEOW_BOT_IMAGE=meow-bot:build-42",
        "MEOW_ASTERISK_IMAGE=meow-asterisk:build-42",
        "MEOW_PULL_POLICY=never",
    ]
    log = (tmp_path / "commands").read_text()
    for service in ("bot", "asterisk"):
        assert f"tag {source}-{service}:{revision} meow-{service}:build-42" in log


@pytest.mark.parametrize(
    "bad",
    [
        "linux/arm64 REV build-42",
        "linux/amd64 other build-42",
        "linux/amd64 REV build-43",
    ],
)
def test_reject_mismatched_images(tmp_path, installer, bad):
    revision = "a" * 40
    installer.update(REVISION=revision, BAD=bad.replace("REV", revision))
    (tmp_path / ".env").touch()
    pin = tmp_path / ".env.d/images.env"
    pin.parent.mkdir()
    pin.write_text("MEOW_REVISION=previous\n")
    (tmp_path / "fake/docker").write_text(
        '#!/bin/sh\ncase "$*" in\n'
        '  "image inspect"*asterisk:*) echo "$BAD" ;;\n'
        '  "image inspect"*) echo "linux/amd64 $REVISION build-42" ;;\n'
        "  tag*) touch tagged ;;\n"
        "esac\n"
    )
    result = subprocess.run(
        ["scripts/prebuilt"], cwd=tmp_path, env=installer, check=False
    )
    assert result.returncode != 0
    assert pin.read_text() == "MEOW_REVISION=previous\n"
    assert not (tmp_path / "tagged").exists()


@pytest.mark.parametrize(
    ("path", "error", "retry"),
    [
        ("docs/operations.md", " bot Error manifest unknown", True),
        ("README.md", "ghcr.io/staaoposten/meowsterisk-asterisk:HEAD: not found", True),
        ("bot/accounts.py", " bot Error manifest unknown", False),
        ("docs/operations.md", " bot Error denied", False),
        ("docs/operations.md", " db Error manifest unknown", False),
    ],
)
def test_missing_image(tmp_path, installer, path, error, retry):
    (tmp_path / "fake/git").unlink()

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.org", *args],
            cwd=tmp_path,
            env=installer,
            text=True,
        ).strip()

    git("init", "-q")
    git("commit", "--allow-empty", "-m", "Published")
    published = git("rev-parse", "HEAD")
    change = tmp_path / path
    change.parent.mkdir(exist_ok=True)
    change.write_text("changed")
    git("add", path)
    git("commit", "-m", "Unpublished")
    head = git("rev-parse", "HEAD")
    (tmp_path / ".env").touch()
    pin = tmp_path / ".env.d/images.env"
    pin.parent.mkdir()
    pin.write_text("MEOW_REVISION=previous\n")
    (tmp_path / "fake/docker").write_text(
        '#!/bin/sh\nif [ "$1" = image ]; then echo "linux/amd64 $PUBLISHED legacy"; fi\n'
        '[ "$1" = compose ] || exit 0\n'
        'cat "$MEOW_IMAGE_FILE" >> attempts\n'
        'grep -q "$PUBLISHED" "$MEOW_IMAGE_FILE" && exit 0\n'
        'echo "$ERROR" >&2\nexit 1\n'
    )
    installer.update(ERROR=error.replace("HEAD", head), PUBLISHED=published)
    result = subprocess.run(
        ["scripts/prebuilt"], cwd=tmp_path, env=installer, check=False
    )
    assert (result.returncode == 0) == retry
    expected = [head, published] if retry else [head]
    assert (tmp_path / "attempts").read_text().splitlines() == [
        f"MEOW_REVISION={rev}" for rev in expected
    ]
    assert pin.read_text() == f"MEOW_REVISION={published if retry else 'previous'}\n"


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
