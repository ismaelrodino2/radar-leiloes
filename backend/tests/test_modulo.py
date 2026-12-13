import os
import subprocess
import sys


def test_python_m_radar_mostra_a_ajuda() -> None:
    r = subprocess.run(
        [sys.executable, "-m", "radar", "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    assert r.returncode == 0, r.stderr
    assert "funil" in r.stdout
