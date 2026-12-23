"""Owner-approved Codex CLI setup/update; never invokes inference or login."""
import asyncio
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import stat
import tempfile
import time

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool

from app.matching.provider import VERSION, Unavailable, run
from app.workspace import private

router = APIRouter(prefix="/api/profile/discovery/agent/codex", tags=["Codex setup"])
REGISTRY = "https://registry.npmjs.org/"
LATEST_URL = REGISTRY + "@openai%2fcodex/latest"
VERSION_PATTERN = re.compile(r"\d{1,4}\.\d{1,4}\.\d{1,4}")
INSTALL_TIMEOUT = 180
MIN_FREE = 750 * 1024 * 1024


class SetupError(Exception):
    pass


def tool_env(home):
    # No inherited authentication, registry tokens or package-manager settings.
    return {"HOME": str(home), "CODEX_HOME": str(home),
            "PATH": os.environ.get("PATH", os.defpath), "LANG": "C.UTF-8",
            "RUST_LOG": "off", "NO_COLOR": "1"}


async def local_version(binary, pattern):
    if not binary or not os.path.isabs(binary):
        return None
    try:
        # Version-only probe has no access to the configured authentication home.
        with tempfile.TemporaryDirectory(prefix="jobagent-cli-check-") as tmp:
            output = await run([binary, "--version"], tmp, tool_env(tmp))
        match = re.fullmatch(pattern, output.decode("ascii"))
        return match[1] if match else None
    except (OSError, RuntimeError, UnicodeError, TimeoutError, Unavailable):
        return None


def tool_signature(path):
    if not path:
        return None
    try:
        info = Path(path).stat()
        return path, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
    except OSError:
        return path, None


class NodeTools:
    """Short-lived display cache; actual installer obtains a fresh snapshot."""
    def __init__(self):
        self.key = None
        self.result = None
        self.until = 0.0

    async def inspect(self, *, fresh=False):
        node, npm = shutil.which("node"), shutil.which("npm")
        key = (tool_signature(node), tool_signature(npm))
        if not fresh and self.key == key and self.result is not None and time.monotonic() < self.until:
            return self.result
        node_version, npm_version = await asyncio.gather(
            local_version(node, r"v(\d{1,4}\.\d{1,4}\.\d{1,4})"),
            local_version(npm, r"(\d{1,4}\.\d{1,4}\.\d{1,4})"),
        )
        self.key = key
        self.result = node_version, npm_version, npm
        self.until = time.monotonic() + (60 if node_version and npm_version else 5)
        return self.result


def supported_node(version):
    return bool(version and int(version.split(".")[0]) >= 16)


def login_command(provider):
    if not provider.binary:
        return None
    # Only return a literal copyable command to the local owner; never execute it.
    binary = shlex.quote(provider.binary)
    return (
        'cd "$HOME"\n'
        "umask 077\n"
        'install -d -m 700 "$HOME/.jobagent-codex"\n'
        "(\n"
        "  unset OPENAI_API_KEY CODEX_API_KEY CODEX_ACCESS_TOKEN\n"
        '  export CODEX_HOME="$HOME/.jobagent-codex"\n'
        f"""  {binary} -c 'forced_login_method="chatgpt"' -c 'cli_auth_credentials_store="file"' login\n"""
        f"  {binary} login status\n"
        ")"
    )


def npm_update_target(provider, version):
    """Identify the actual user-owned npm global package behind the selected CLI.

    Do not infer install method from the presence of npm alone. If a binary was
    installed another way, offer its official terminal instructions instead.
    """
    if not provider.binary or not version:
        return None
    try:
        binary = Path(provider.binary)
        if binary.name != "codex" or binary.parent.name != "bin":
            return None
        prefix = binary.parent.parent.resolve(strict=True)
        package = prefix / "lib/node_modules/@openai/codex"
        expected = package / "bin/codex.js"
        if binary.resolve(strict=True) != expected.resolve(strict=True):
            return None
        if not expected.resolve(strict=True).is_relative_to(package.resolve(strict=True)):
            return None
        for directory in (prefix, prefix / "bin", prefix / "lib", prefix / "lib/node_modules",
                          prefix / "lib/node_modules/@openai", package):
            info = directory.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
                return None
        metadata = package / "package.json"
        meta_info = metadata.lstat()
        if (not stat.S_ISREG(meta_info.st_mode) or meta_info.st_uid != os.getuid()
                or meta_info.st_mode & 0o022 or meta_info.st_size > 65536):
            return None
        values = json.loads(metadata.read_bytes())
        if values.get("name") != "@openai/codex" or values.get("version") != version:
            return None
        return prefix
    except (OSError, RuntimeError, ValueError, AttributeError):
        return None


async def inspect_provider(provider, tools, *, refresh=False):
    provider.refresh_binary()
    version = await local_version(provider.binary, r"codex-cli (\d{1,4}\.\d{1,4}\.\d{1,4})")
    if not provider.binary:
        connection = "missing"
    elif version != VERSION:
        connection = "unsupported" if version else "unreadable"
    else:
        try:
            private(provider.home, directory=True)
            private(provider.home / "auth.json")
            login = await run([provider.binary, "login", "status"], provider.home, provider.env, status=True)
            connection = "ready" if login == b"Logged in using ChatGPT" else "login_required"
        except FileNotFoundError:
            connection = "login_required"
        except RuntimeError:
            connection = "unsafe_auth"
        except (OSError, TimeoutError, Unavailable):
            connection = "login_required"
    # An interactive terminal login should be visible immediately to the CV badge.
    if refresh or connection != "ready" or not provider.ready:
        provider.checked = 0
    if connection != "ready":
        provider.ready = False
    node, npm, _ = tools
    managed_exists = provider.managed_prefix.exists() or provider.managed_prefix.is_symlink()
    blocker = ("existing_cli" if connection in {"unsupported", "unreadable"} else
               "supported" if connection != "missing" else
               "custom_override" if provider.custom_override else "managed_exists" if managed_exists else
               "node" if not supported_node(node) else "npm" if not npm else None)
    target = npm_update_target(provider, version)
    update_blocker = ("not_npm" if target is None else "node" if not supported_node(node)
                      else "npm" if not npm else None)
    return {
        "connection": connection, "installed_version": version, "supported_version": VERSION,
        "node_version": node, "npm_version": npm, "requires_node": not supported_node(node),
        "custom_override": provider.custom_override,
        "can_install": blocker is None, "install_blocker": blocker,
        "managed_exists": managed_exists, "cli_path": provider.binary,
        "can_update_existing": update_blocker is None,
        "update_blocker": update_blocker,
        "login_command": login_command(provider) if version == VERSION else None,
    }


async def registry_latest():
    try:
        async with asyncio.timeout(8), httpx.AsyncClient(trust_env=False, timeout=5, follow_redirects=False) as client:
            async with client.stream("GET", LATEST_URL, headers={"Accept": "application/json"}) as response:
                response.raise_for_status()
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > 262144:
                        raise SetupError("The registry response was too large.")
        result = json.loads(data)
        version = result.get("version")
        if result.get("name") != "@openai/codex" or not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version):
            raise SetupError("Could not verify the published stable Codex CLI version.")
        return version
    except (httpx.HTTPError, ValueError, AttributeError, TimeoutError):
        raise SetupError("Could not check the official npm registry. Try again later.") from None


def newer(left, right):
    return tuple(map(int, left.split("."))) > tuple(map(int, right.split(".")))


def prepare_root(root):
    # The regular ~/.local parent may be 0755, but must not permit writes by others.
    root.parent.mkdir(mode=0o700, exist_ok=True)
    info = root.parent.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise SetupError("The local installation parent is not an owner-controlled directory.")
    root.mkdir(mode=0o700, exist_ok=True)
    private(root, directory=True)
    if shutil.disk_usage(root).free < MIN_FREE:
        raise SetupError("Free at least 750 MiB of disk space before installing Codex.")


async def install_npm(npm, stage):
    # Staging is an empty owner-only directory, never the owner's project or
    # normal npm configuration. Only the exact allowlisted package is requested.
    cache = stage / ".download-cache"
    user_config, global_config = stage / ".npm-userconfig", stage / ".npm-globalconfig"
    user_config.touch(mode=0o600)
    global_config.touch(mode=0o600)
    args = [npm, "install", "--prefix", str(stage), "--registry", REGISTRY,
            "--global=false", "--no-audit", "--no-fund", "--ignore-scripts", "--include=optional", "--save-exact",
            "--fetch-retries=0", "--fetch-timeout=120000",
            "--cache", str(cache), "--userconfig", str(user_config), "--globalconfig", str(global_config),
            "@openai/codex@" + VERSION]
    env = tool_env(stage) | {"NPM_CONFIG_UPDATE_NOTIFIER": "false"}
    proc = await asyncio.create_subprocess_exec(
        *args, cwd=stage, env=env, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        async with asyncio.timeout(INSTALL_TIMEOUT):
            if await proc.wait():
                raise SetupError("npm could not install the supported release. Check network access and disk space.")
    finally:
        if proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await proc.wait()
    if cache.exists():
        shutil.rmtree(cache)
    user_config.unlink(missing_ok=True)
    global_config.unlink(missing_ok=True)


async def update_global_npm(npm, prefix, version):
    # Use only the resolved, owner-controlled prefix of the detected package,
    # with a fixed registry, package, version, and no user npm configuration.
    if not VERSION_PATTERN.fullmatch(version):
        raise SetupError("Invalid Codex release version.")
    with tempfile.TemporaryDirectory(prefix="jobagent-codex-update-") as tmp:
        stage = Path(tmp)
        user_config, global_config = stage / "user.npmrc", stage / "global.npmrc"
        user_config.touch(mode=0o600)
        global_config.touch(mode=0o600)
        args = [npm, "install", "--global", "--prefix", str(prefix), "--registry", REGISTRY,
                "--no-audit", "--no-fund", "--ignore-scripts", "--include=optional",
                "--fetch-retries=0", "--fetch-timeout=120000",
                "--cache", str(stage / "cache"), "--userconfig", str(user_config),
                "--globalconfig", str(global_config), "@openai/codex@" + version]
        proc = await asyncio.create_subprocess_exec(
            *args, cwd=stage, env=tool_env(stage) | {"NPM_CONFIG_UPDATE_NOTIFIER": "false"},
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL, start_new_session=True,
        )
        try:
            async with asyncio.timeout(INSTALL_TIMEOUT):
                if await proc.wait():
                    raise SetupError("npm could not update the existing Codex CLI. Check the installation in your terminal.")
        finally:
            if proc.returncode is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                await proc.wait()


class CodexSetup:
    def __init__(self):
        self.task = None
        self.tools = NodeTools()
        self.stage = None
        self.started = None
        self.finished = None
        self.error = None

    @property
    def running(self):
        return self.task is not None and not self.task.done()

    def progress(self):
        return {"installing": self.running, "stage": self.stage, "elapsed_seconds":
                int((self.finished or time.monotonic()) - self.started) if self.started is not None else 0,
                "install_error": self.error}

    async def install(self, provider, cv_lock):
        try:
            async with cv_lock, provider.lock:
                self.stage = "Checking local prerequisites"
                tools = await self.tools.inspect(fresh=True)
                snapshot = await inspect_provider(provider, tools, refresh=True)
                if not snapshot["can_install"]:
                    reason = {
                        "node": "Node.js 16 or later is required by the Codex npm package.",
                        "existing_cli": "An existing Codex CLI was detected. Update that installation instead.",
                        "npm": "npm is not available on the JobAgent service PATH.",
                        "custom_override": "An owner-configured CLI path is active and will not be changed.",
                        "managed_exists": "The dedicated release directory already exists. No files were replaced.",
                        "supported": "The supported CLI is already installed.",
                    }.get(snapshot["install_blocker"], "The supported install is not available.")
                    raise SetupError(reason + " Refresh the setup status.")
                _, _, npm = tools
                if not npm:
                    raise SetupError("npm is not available to the JobAgent service.")
                prepare_root(provider.install_root)
                destination = provider.managed_prefix
                if destination.exists() or destination.is_symlink():
                    raise SetupError("The dedicated release directory already exists. No files were replaced.")
                # A failed, interrupted or timed-out download cannot alter the
                # previous CLI or any existing npm prefix.
                with tempfile.TemporaryDirectory(prefix="staging-", dir=provider.install_root) as tmp:
                    stage = Path(tmp)
                    self.stage = "Downloading the supported npm package"
                    await install_npm(npm, stage)
                    self.stage = "Verifying the installed CLI"
                    binary = stage / "node_modules" / ".bin" / "codex"
                    if (not binary.resolve(strict=True).is_relative_to(stage.resolve())
                            or await local_version(str(binary), r"codex-cli (\d{1,4}\.\d{1,4}\.\d{1,4})") != VERSION):
                        raise SetupError("Installed package failed the exact CLI version check.")
                    if destination.exists() or destination.is_symlink():
                        raise SetupError("The destination changed during installation. No files were replaced.")
                    # Same-filesystem rename publishes the complete verified tree.
                    # A private parent excludes other users; never delete or modify any existing CLI.
                    stage.rename(destination)
                provider.refresh_binary()
                provider.checked = 0
                provider.ready = False
                self.stage = "Installation complete"
        except SetupError as exc:
            self.error = str(exc)
            self.stage = "Installation failed"
        except TimeoutError:
            self.error = "Installation reached its time limit. Check your connection and retry."
            self.stage = "Installation failed"
        except (OSError, RuntimeError, Unavailable):
            self.error = "The dedicated CLI directory or package could not be safely installed. No global installation was changed."
            self.stage = "Installation failed"
        except asyncio.CancelledError:
            self.stage = "Installation interrupted"
            raise
        finally:
            self.finished = time.monotonic()

    async def update_existing(self, provider, cv_lock, version):
        try:
            async with cv_lock, provider.lock:
                self.stage = "Checking the existing Codex CLI"
                tools = await self.tools.inspect(fresh=True)
                snapshot = await inspect_provider(provider, tools, refresh=True)
                installed = snapshot["installed_version"]
                prefix = npm_update_target(provider, installed)
                if not snapshot["can_update_existing"] or prefix is None or not tools[2]:
                    raise SetupError("This is not a verified user-owned npm global Codex installation. Use its original installer in your terminal.")
                if not installed or not newer(version, installed):
                    raise SetupError("The requested version is not newer than the installed Codex CLI.")
                if version != VERSION and version != await registry_latest():
                    raise SetupError("The stable Codex release changed. Check for updates and confirm again.")
                # Recheck the executable and exact prefix after the registry request.
                provider.refresh_binary()
                if npm_update_target(provider, installed) != prefix:
                    raise SetupError("The detected installation changed. Refresh status.")
                self.stage = "Updating your existing Codex CLI"
                await update_global_npm(tools[2], prefix, version)
                self.stage = "Verifying Codex CLI version"
                provider.refresh_binary()
                if (await local_version(provider.binary, r"codex-cli (\d{1,4}\.\d{1,4}\.\d{1,4})") != version
                        or npm_update_target(provider, version) != prefix):
                    raise SetupError("The updated version or path could not be verified. Check codex --version in your terminal.")
                provider.checked = 0
                provider.ready = False
                self.stage = "Codex CLI update complete"
        except SetupError as exc:
            self.error = str(exc)
            self.stage = "Codex CLI update failed"
        except (OSError, RuntimeError, TimeoutError, Unavailable):
            self.error = "Could not safely update the detected Codex CLI. Check your terminal and retry."
            self.stage = "Codex CLI update failed"
        except asyncio.CancelledError:
            self.stage = "Codex CLI update interrupted"
            raise
        finally:
            self.finished = time.monotonic()

    def start_update(self, provider, cv_lock, version):
        self.started = time.monotonic()
        self.finished = self.error = None
        self.stage = "Preparing Codex CLI update"
        self.task = asyncio.create_task(self.update_existing(provider, cv_lock, version))

    def start(self, provider, cv_lock):
        self.started = time.monotonic()
        self.finished = self.error = None
        self.stage = "Preparing installation"
        self.task = asyncio.create_task(self.install(provider, cv_lock))

    async def stop(self):
        if self.running:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)


class ConfirmInstall(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirm: StrictBool
    version: str


@router.get("/setup")
async def setup_status(request: Request, refresh: bool = False):
    state = request.app.state
    operation = state.codex_setup
    provider = state.provider
    if operation.running or provider.lock.locked() or state.cv_lock.locked():
        return {"connection": "busy", "supported_version": VERSION, "can_install": False, "install_blocker": "busy", **operation.progress()}
    async with provider.lock:
        tools = await operation.tools.inspect(fresh=refresh)
        snapshot = await inspect_provider(provider, tools, refresh=refresh)
    return snapshot | operation.progress()


@router.get("/updates")
async def check_updates():
    try:
        latest = await registry_latest()
    except SetupError as exc:
        raise HTTPException(503, str(exc)) from None
    return {"latest_version": latest, "supported_version": VERSION,
            "newer_release": newer(latest, VERSION)}


@router.post("/install", status_code=202)
async def confirm_install(body: ConfirmInstall, request: Request):
    state = request.app.state
    if not body.confirm or body.version != VERSION:
        raise HTTPException(422, "Confirm installation of JobAgent's exact supported CLI version.")
    if state.codex_setup.running or state.cv_lock.locked() or state.provider.lock.locked():
        raise HTTPException(409, "Wait for the current CV or setup operation to finish.")
    state.codex_setup.start(state.provider, state.cv_lock)
    return state.codex_setup.progress()


@router.post("/update", status_code=202)
async def confirm_update(body: ConfirmInstall, request: Request):
    state = request.app.state
    if not body.confirm or not VERSION_PATTERN.fullmatch(body.version):
        raise HTTPException(422, "Confirm an exact stable Codex CLI update version.")
    if state.codex_setup.running or state.cv_lock.locked() or state.provider.lock.locked():
        raise HTTPException(409, "Wait for the current CV or setup operation to finish.")
    state.codex_setup.start_update(state.provider, state.cv_lock, body.version)
    return state.codex_setup.progress()
