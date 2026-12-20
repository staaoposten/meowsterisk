import os
import shutil
import subprocess
from pathlib import Path


def test_setup(tmp_path):
    for path in ("setup.sh", ".env.example", "scripts", ".env.d"):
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
        env={"PATH": os.environ["PATH"]},
    )
    assert result.returncode == 0
    env = tmp_path / ".env"
    first = env.read_text()
    assert "SIP_PORT=5060" in first
    assert env.stat().st_mode & 0o077 == 0
    subprocess.run(["./setup.sh", "--configure"], cwd=tmp_path, check=True)
    assert env.read_text() == first
    for bad in ("SIP_PORT=5", "UNKNOWN=1", "BAD=$(touch unsafe)"):
        env.write_text(first + bad + "\n")
        assert subprocess.call(["./setup.sh", "--configure"], cwd=tmp_path)
        assert not (tmp_path / "unsafe").exists()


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
