"""The root launcher forwards commands to the existing service CLI."""
import json
import os
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[2]


def test_root_launcher_is_executable_and_preserves_usage(tmp_path):
    launcher = ROOT / "jobagent"
    assert os.access(launcher, os.X_OK)
    for args in ([], ["--help"], ["unknown-command"]):
        direct = subprocess.run(
            [ROOT / "scripts/jobagent", *args], cwd=tmp_path, capture_output=True, text=True
        )
        wrapped = subprocess.run(
            [launcher, *args], cwd=tmp_path, capture_output=True, text=True
        )
        assert wrapped.returncode == direct.returncode == 2
        assert wrapped.stdout == direct.stdout
        assert wrapped.stderr == direct.stderr


def test_root_launcher_forwards_commands_and_exit_codes(tmp_path):
    # Use a fake service manager so this test never touches a real systemd unit.
    checkout = tmp_path / "checkout with spaces"
    (checkout / "scripts").mkdir(parents=True)
    shutil.copy2(ROOT / "jobagent", checkout / "jobagent")
    shutil.copy2(ROOT / "scripts/jobagent", checkout / "scripts/jobagent")
    tools = tmp_path / "tools"
    tools.mkdir()
    executable = """#!/usr/bin/env python3
import json, os, sys
print(json.dumps({"cwd": os.getcwd(), "args": sys.argv[1:]}))
sys.exit(17)
"""
    for name in ("systemctl", "journalctl"):
        stub = tools / name
        stub.write_text(executable)
        stub.chmod(0o755)

    env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"}
    cases = [
        (["status"], ["--user", "status", "jobagent.service"]),
        (
            ["logs", "--since", "2 hours ago", "--grep", "one; two"],
            ["--user-unit=jobagent.service", "-n", "100", "--since", "2 hours ago", "--grep", "one; two"],
        ),
    ]
    for args, expected in cases:
        result = subprocess.run(
            [checkout / "jobagent", *args], cwd=tmp_path, env=env, capture_output=True, text=True
        )
        assert result.returncode == 17
        assert json.loads(result.stdout) == {"cwd": str(checkout), "args": expected}
        assert not result.stderr
