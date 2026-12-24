"""Fixed local updater, runnable outside the dashboard's systemd service.

This file intentionally uses only the standard library; the application venv
may be rebuilt during the update. No browser-supplied paths or command strings.
"""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler

SHA = re.compile(r"[0-9a-f]{40}")
ORIGIN = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([A-Za-z0-9][A-Za-z0-9-]{0,38})/(jobAgent)(?:\.git)?", re.I)
STATE = "app-update.json"
UNIT = "jobagent-update.service"
SERVICE = "jobagent.service"
GIT = "/usr/bin/git"
SYSTEMCTL = "/usr/bin/systemctl"
SYSTEMD_RUN = "/usr/bin/systemd-run"
PYTHON = "/usr/bin/python3"
GIT_OPTIONS = ["-c", "core.hooksPath=/dev/null", "-c", "credential.helper=", "-c", "protocol.file.allow=never", "-c", "protocol.ext.allow=never"]


class UpdateError(Exception):
    pass


def command(args, *, root, env, timeout=10, capture=True):
    return subprocess.run(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, check=False, text=True, timeout=timeout)


def git(root, env, *args, timeout=12, capture=True):
    result = command([GIT, *GIT_OPTIONS, *args], root=root, env=env, timeout=timeout, capture=capture)
    if result.returncode:
        raise UpdateError("Git could not complete the requested operation.")
    return (result.stdout or "").strip()


def local_env():
    env = os.environ.copy()
    # Do not inherit Git repository/credential overrides from the environment.
    for key in list(env):
        if key.startswith("GIT_"):
            env.pop(key)
    env.update(GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/bin/false", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null")
    home = Path.home()
    base = env.get("PATH", "/usr/bin:/bin")
    # The service often lacks the interactive shell's nvm PATH.
    nvm = home / ".nvm/versions/node"
    def parts(path):
        return tuple(map(int, re.findall(r"\d+", path.name)))
    candidates = sorted((p for p in nvm.glob("v*") if re.fullmatch(r"v\d+\.\d+\.\d+", p.name)),
                        key=parts, reverse=True)
    extra = [str(p / "bin") for p in candidates if parts(p)[0] >= 24 and (p / "bin/node").is_file()]
    env["PATH"] = os.pathsep.join(dict.fromkeys(extra + [base, str(home/".local/bin"), str(home/".cargo/bin"), "/usr/local/bin", "/usr/bin", "/bin"]))
    return env


def inspect(root, env):
    metadata = root.lstat()
    if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.getuid():
        raise UpdateError("The JobAgent directory is not owned by the running Linux user. Use your own checkout.")
    if metadata.st_mode & 0o022:
        raise UpdateError("The JobAgent directory is writable by other users or groups. Remove group/other write permission in your own checkout, then refresh status.")
    if git(root, env, "rev-parse", "--show-toplevel") != str(root):
        raise UpdateError("The running app is not an unpacked Git checkout.")
    if git(root, env, "symbolic-ref", "--short", "HEAD") != "main":
        raise UpdateError("Switch to the main branch in your terminal before updating.")
    if git(root, env, "status", "--porcelain", "--untracked-files=normal"):
        raise UpdateError("Your checkout has local changes. Commit or stash them before updating.")
    remote = git(root, env, "remote", "get-url", "origin")
    match = ORIGIN.fullmatch(remote)
    if not match:
        raise UpdateError("Only a public GitHub JobAgent origin is supported by dashboard updates.")
    # HTTPS for the public repository avoids depending on the terminal's SSH agent.
    url = "https://github.com/" + match[1] + "/" + match[2] + ".git"
    revision = git(root, env, "rev-parse", "HEAD")
    if not SHA.fullmatch(revision):
        raise UpdateError("Could not identify the installed Git revision.")
    # Local URL rewrites can redirect a Git fetch. Refuse rather than guess.
    rewrites = command([GIT, "config", "--includes", "--get-regexp", r"^url\..*\.insteadof$"], root=root, env=env)
    if rewrites.returncode != 1:
        raise UpdateError("Custom Git URL rewrites require a terminal update.")
    return revision, url


def prerequisites(root, env):
    for tool in ("node", "npm", "uv"):
        if not shutil.which(tool, path=env["PATH"]):
            raise UpdateError(f"{tool} is not available to the JobAgent service. Use the terminal setup guide.")
    try:
        result = command([shutil.which("node", path=env["PATH"]), "--version"], root=root, env=env)
        if result.returncode or not re.fullmatch(r"v\d+\.\d+\.\d+", result.stdout.strip()) or int(result.stdout.split(".")[0][1:]) < 24:
            raise UpdateError("Node.js 24 or newer is required to rebuild JobAgent. Use the terminal setup guide.")
    except (OSError, subprocess.SubprocessError):
        raise UpdateError("Could not verify the installed Node.js version.") from None


def latest(root, env, remote):
    output = git(root, env, "ls-remote", "--exit-code", remote, "refs/heads/main", timeout=25)
    fields = output.split()
    if len(fields) != 2 or fields[1] != "refs/heads/main" or not SHA.fullmatch(fields[0]):
        raise UpdateError("GitHub did not return a valid main revision.")
    return fields[0]


def release_version(remote, revision):
    """Best-effort display only; installation is always bound to the Git SHA."""
    match = ORIGIN.fullmatch(remote)
    if not match or not SHA.fullmatch(revision):
        return None
    url = f"https://raw.githubusercontent.com/{match[1]}/{match[2]}/{revision}/frontend/package.json"
    try:
        with build_opener(ProxyHandler({})).open(url, timeout=5) as response:
            raw = response.read(16385)
        if len(raw) > 16384:
            return None
        version = json.loads(raw).get("version")
        return version if isinstance(version, str) and re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", version) else None
    except (OSError, ValueError, AttributeError):
        return None


def write_state(workspace, **state):
    directory = workspace.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.getuid() or directory.st_mode & 0o077:
        raise UpdateError("The updater requires an owner-only workspace.")
    path = workspace / STATE
    if path.exists() or path.is_symlink():
        metadata = path.lstat()
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
            raise UpdateError("The updater state file is not private.")
    with tempfile.NamedTemporaryFile(mode="w", dir=workspace, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(state | {"updated": int(time.time())}, file)
            file.flush()
            os.fsync(file.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def worker(root, workspace, base, target, remote, *, env=None):
    """Preflight before stopping; never force-pull, reset or restore data."""
    env = local_env() if env is None else env
    step, backup, stopped, advanced, prepared = "checking", None, False, False, False
    def stage(name, message):
        nonlocal step
        step = name
        print("JobAgent updater:", message, flush=True)
        write_state(workspace, state="running", stage=step, message=message, base=base, target=target, backup=backup)
    def run(args, timeout=30, capture=False):
        result = command(args, root=root, env=env, timeout=timeout, capture=capture)
        if result.returncode:
            raise UpdateError(f"Update failed during {step}.")
        return (result.stdout or "").strip()
    try:
        if not SHA.fullmatch(base) or not SHA.fullmatch(target) or base == target:
            raise UpdateError("Invalid update revision.")
        if inspect(root, env) != (base, remote):
            raise UpdateError("The checkout changed after confirmation.")
        prerequisites(root, env)
        stage("fetching", "Checking the approved update before stopping JobAgent.")
        git(root, env, "fetch", "--no-tags", "--no-recurse-submodules", remote, "refs/heads/main", timeout=60, capture=False)
        if git(root, env, "rev-parse", "FETCH_HEAD") != target:
            raise UpdateError("GitHub main changed after confirmation. Check for updates again.")
        try:
            git(root, env, "merge-base", "--is-ancestor", base, target)
        except UpdateError:
            raise UpdateError("Local main cannot fast-forward to the approved revision. No files were changed.") from None
        if inspect(root, env) != (base, remote):
            raise UpdateError("The checkout changed while fetching.")
        stage("stopping", "Stopping JobAgent safely; this tab will reconnect.")
        run([SYSTEMCTL, "--user", "stop", SERVICE], timeout=240)
        stopped = True
        stage("backup", "Creating and validating a private backup.")
        output = run([str(root/"jobagent"), "backup", "create"], timeout=240, capture=True)
        candidate = output.splitlines()[-1].strip() if output else ""
        if not re.fullmatch(r"backup-[0-9TZ]+-[0-9a-f]{8}", candidate):
            raise UpdateError("Backup completion could not be verified.")
        backup = candidate
        if not (workspace / "backups" / backup / "manifest.json").is_file():
            raise UpdateError("Backup is not in the active workspace.")
        run([str(root/"jobagent"), "backup", "validate", backup], timeout=240)
        stage("installing", "Applying the approved revision and rebuilding dependencies.")
        if inspect(root, env) != (base, remote):
            raise UpdateError("The checkout changed before installation.")
        git(root, env, "merge", "--ff-only", "--no-edit", target, timeout=45, capture=False)
        advanced = True
        if git(root, env, "rev-parse", "HEAD") != target:
            raise UpdateError("The installed revision did not match the approval.")
        run([str(root/"jobagent"), "update"], timeout=1200)
        prepared = True
        if git(root, env, "rev-parse", "HEAD") != target:
            raise UpdateError("The checkout changed during rebuilding.")
        stage("starting", "Restarting JobAgent and checking the local health endpoint.")
        run([SYSTEMCTL, "--user", "start", SERVICE], timeout=60)
        for _ in range(30):
            try:
                with build_opener(ProxyHandler({})).open("http://127.0.0.1:8000/api/health", timeout=2) as reply:
                    if json.load(reply).get("status") == "ready":
                        write_state(workspace, state="complete", stage="complete", message="Update installed and service is ready.",
                                    base=base, target=target, backup=backup)
                        return
            except (OSError, ValueError):
                pass
            time.sleep(2)
        raise UpdateError("Updated service did not become ready.")
    except (UpdateError, OSError, subprocess.SubprocessError, ValueError) as error:
        # Before changing code, bring the original service back. After a
        # failed rebuild or migration, never silently overwrite the backup.
        if stopped and not advanced:
            try:
                if git(root, env, "rev-parse", "HEAD") != base:
                    raise UpdateError("Checkout changed during update.")
                run([SYSTEMCTL, "--user", "start", SERVICE], timeout=60)
            except (UpdateError, OSError, subprocess.SubprocessError):
                pass
        message = str(error) if isinstance(error, UpdateError) else f"Update failed during {step}."
        if advanced and not prepared:
            message += " The backup is retained; finish the update from the terminal."
        write_state(workspace, state="failed", stage=step, message=message, base=base, target=target, backup=backup)


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit("Invalid updater arguments.")
    # Let the authenticated dashboard receive its accepted response first.
    time.sleep(2)
    worker(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5])
