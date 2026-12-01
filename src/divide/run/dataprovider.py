"""Template data providers (H1b): a PHP script of the project prints a template's data as JSON.

``.div/data-files.json`` names the provider of a template (:class:`divide.run.datafiles.Provider`).
It runs only when the user asks for it (Run > Refresh template data), never while a project
opens, a template is typed, completed or checked, nor for divide's MCP server, which only reads
what the last refresh kept. What it prints is kept as the template's **snapshot**, which
rendering, the render trace, the checks and completion use as the template's data.

**The contract** (version 1). divide runs ``php -d memory_limit=256M -d xdebug.mode=off
-d display_errors=stderr -d log_errors=0 SCRIPT [ARGS...]`` with the PHP divide uses (Options), in the project's
folder, with stdin closed and ``DIVIDE_TEMPLATE`` (the template, relative to the project) and
``DIVIDE_DATA_PROVIDER=1`` in its environment. It succeeds when it exits with 0 and its standard
output is one JSON object in UTF-8, strict JSON (``NaN`` and ``Infinity`` are refused). Its standard
error is shown in divide's diagnostics, and not kept on disk: the snapshot records only its size.

**The script that runs is the script that was reviewed.** A refresh gets the SHA-256 of the script
the user saw (the trust question, or the changes since the last snapshot) and reads the script
again just before starting PHP: if it changed in between, nothing runs. It reads it once more when
PHP has ended: if it changed while PHP ran, the output is not kept. What remains is the moment
between that check and PHP opening the file, and files the script itself includes or reads, which
are not checked: a provider is trusted code of the project, and these checks catch a script that
changed unexpectedly, not a determined attacker on the same machine.

**Limits.** The provider's own time limit (``timeout_seconds``, 10 by default, at most 60), 5 MB
of standard output and 64 KB of standard error kept. Both outputs are read while it runs: past
5 MB of output it is stopped then, not after. Cancelling the refresh kills it, and it is started
with :func:`turboframe.process.start`, so it never outlives divide.

**Trust.** A provider is real PHP with real effects, on the user's machine: it is not a sandbox.
The first refresh asks; the answer is kept in the user's settings (never in the project), bound to
the project and the provider's definition (template, script, arguments). Another script or other
arguments ask again. Trusting Run, a Flow or a Mock Simulation does not trust a provider, nor the
other way round. :func:`revoke` withdraws it.

**Snapshots** live in ``.div/data-snapshots/`` (a ``.gitignore`` there keeps them out of version
control), one file per template, readable and writable only by the user. They are never read or
written through a symbolic link, as ``.div/data-files.json`` is not. A snapshot holds the data,
the definition it came from, the script's SHA-256 and text, and the last refresh's diagnostics.

- A snapshot of another definition is never used: the template has no valid snapshot.
- When the script changed since the snapshot (its SHA-256), the snapshot is **stale**: it is still
  the last valid data, and the next refresh first shows what changed in the script.
- A failed refresh keeps the last valid data, and records the failure for the diagnostics.
- A template whose provider has no valid snapshot has no data: divide never falls back silently
  to Div's convention or another file.
"""
from __future__ import annotations

import asyncio
import difflib
import hashlib
import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from divide import config
from divide.i18n import _
from turboframe import process as children
from divide.run import datafiles
from divide.run.datafiles import Provider

FORMAT = "divide.template-data-snapshot"
VERSION = 1
FOLDER = "data-snapshots"  # in .div
STDOUT_MAX = 5_000_000
STDERR_KEPT = 65_536
SCRIPT_KEPT = 262_144  # the script's text kept for "what changed" (a larger script: only its hash)
TRUST_KEY = "template_data_provider_trust"
INI = ("-d", "memory_limit=256M", "-d", "xdebug.mode=off", "-d", "display_errors=stderr", "-d", "log_errors=0")


class ProviderError(Exception):
    """The provider cannot run (not trusted, its script missing, outside the project or changed since
    it was reviewed, no php)."""


def _no_constant(name: str):
    raise ValueError(_('{name} is not JSON').format(name=name))


def strict_json(text: str):
    """``json.loads`` without Python's extensions: NaN, Infinity and -Infinity are refused."""
    return json.loads(text, parse_constant=_no_constant)


def digest(text: str | bytes) -> str:
    return hashlib.sha256(text.encode("utf-8") if isinstance(text, str) else text).hexdigest()


def definition_sha256(provider: Provider) -> str:
    return digest(json.dumps(provider.definition(), sort_keys=True, ensure_ascii=False))


# ---------------------------------------------------------------- trust
def _trust_key(root: Path, provider: Provider) -> str:
    return digest(f"{Path(root).resolve()}\0{definition_sha256(provider)}")


def trusted(root: Path, provider: Provider) -> bool:
    saved = config.load().get(TRUST_KEY)
    return isinstance(saved, dict) and _trust_key(root, provider) in saved


def trust(root: Path, provider: Provider) -> None:
    """The user's opt-in for this provider of this project, in their own settings."""
    settings = config.load()
    saved = settings.get(TRUST_KEY) if isinstance(settings.get(TRUST_KEY), dict) else {}
    saved[_trust_key(root, provider)] = {"project": str(Path(root).resolve()), **provider.definition(),
                                         "since": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    settings[TRUST_KEY] = saved
    config.save(settings)


def revoke(root: Path, provider: Provider | None = None) -> int:
    """Withdraws the trust in ``provider`` (None: in every provider of the project); how many were withdrawn."""
    settings = config.load()
    saved = settings.get(TRUST_KEY)
    if not isinstance(saved, dict):
        return 0
    project = str(Path(root).resolve())
    if provider is not None:
        gone = [k for k in saved if k == _trust_key(root, provider)]
    else:
        gone = [k for k, v in saved.items() if isinstance(v, dict) and v.get("project") == project]
    for key in gone:
        del saved[key]
    if gone:
        config.save(settings)
    return len(gone)


# ---------------------------------------------------------------- the script
def script_path(root: Path, provider: Provider) -> Path:
    """The provider's script, inside the project (through links too), or ProviderError."""
    root = Path(root).resolve()
    path = (root / provider.php).resolve()
    if datafiles.relative(root, path) is None:
        raise ProviderError(_('{script} leads outside the project: it is not run').format(script=provider.php))
    if not path.is_file():
        raise ProviderError(_('{script}: no such file in the project').format(script=provider.php))
    return path


@dataclass
class Review:
    """What the user sees before a refresh: the script now, and what changed since the snapshot."""

    script: str
    sha256: str
    previous_sha256: str | None  # the snapshot's (None: no snapshot of this definition)
    diff: list[str] = field(default_factory=list)  # unified diff lines; empty when unchanged or unknown
    previous_unknown: bool = False  # it changed, but the snapshot did not keep the old text

    @property
    def changed(self) -> bool:
        return self.previous_sha256 is not None and self.previous_sha256 != self.sha256


def review(root: Path, provider: Provider) -> Review:
    path = script_path(root, provider)
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    snap = read(root, provider)
    found = Review(text, digest(raw), snap.script_sha256 if snap.state != "none" else None)
    if found.changed:
        if snap.script is None:
            found.previous_unknown = True
        else:
            found.diff = list(difflib.unified_diff(snap.script.splitlines(), text.splitlines(),
                                                   f"{provider.php} ({_('last refresh')})", f"{provider.php} ({_('now')})",
                                                   lineterm=""))
    return found


# ---------------------------------------------------------------- snapshots
def _folder(root: Path, create: bool) -> tuple[Path | None, str | None]:
    """``.div/data-snapshots`` inside the project (never through a link), or a problem."""
    if create:
        try:
            (Path(root).resolve() / datafiles.FILE.parent).mkdir(exist_ok=True)  # mkdir follows no link
        except FileExistsError:
            pass
        except OSError as e:
            return None, _('{folder}: cannot be written ({error})').format(folder=".div", error=e)
    place, problem = datafiles._place(root)
    if place is None:
        return None, problem
    folder = place.parent / FOLDER
    if folder.is_symlink():
        return None, _('.div/{folder} is a symbolic link: not read or written').format(folder=FOLDER)
    if create:
        try:
            folder.mkdir(mode=0o700, exist_ok=True)
            ignore = folder / ".gitignore"
            if not ignore.is_symlink() and not ignore.exists():
                ignore.write_text("# divide's template data snapshots: never versioned\n*\n", encoding="utf-8")
        except OSError as e:
            return None, _('.div/{folder}: cannot be written ({error})').format(folder=FOLDER, error=e)
    if folder.exists() and not folder.is_dir():
        return None, _('.div/{folder} is not a folder').format(folder=FOLDER)
    return folder, None


def snapshot_name(template: str) -> str:
    return digest(template)[:32] + ".json"


@dataclass
class Snapshot:
    """A template's snapshot as divide may use it.

    ``state``: ``none`` (no valid data for this definition), ``valid``, or ``stale`` (the script
    changed since; still the last valid data)."""

    state: str
    data: dict | None = None
    script_sha256: str | None = None
    script: str | None = None
    refreshed_at: str | None = None
    seconds: float | None = None
    failure: dict | None = None  # the last refresh's failure, if it failed after this data
    problem: str | None = None  # why there is no valid snapshot (another definition, unreadable file...)

    @property
    def usable(self) -> bool:
        return self.data is not None


def _load(root: Path, provider: Provider) -> tuple[dict | None, str | None]:
    folder, problem = _folder(root, create=False)
    if folder is None:
        return None, problem
    path = folder / snapshot_name(provider.template)
    if path.is_symlink():
        return None, _('the snapshot of {template} is a symbolic link: not read').format(template=provider.template)
    try:
        value = strict_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError) as e:
        return None, _('the snapshot of {template} cannot be read ({error})').format(template=provider.template, error=e)
    if not isinstance(value, dict) or value.get("format") != FORMAT or value.get("version") != VERSION:
        return None, _('the snapshot of {template} is not one divide wrote').format(template=provider.template)
    return value, None


def read(root: Path, provider: Provider) -> Snapshot:
    """The snapshot of ``provider``'s template, as far as it is valid for this definition. Runs nothing."""
    value, problem = _load(root, provider)
    if value is None:
        return Snapshot("none", problem=problem)
    if value.get("definition_sha256") != definition_sha256(provider) or value.get("template") != provider.template:
        return Snapshot("none", failure=None, problem=_(
            'the snapshot of {template} came from another provider definition: it is not used').format(template=provider.template))
    data = value.get("data")
    failure = value.get("failure") if isinstance(value.get("failure"), dict) else None
    sha = value.get("script_sha256")
    script = value.get("script") if isinstance(value.get("script"), str) else None
    if not isinstance(data, dict):
        return Snapshot("none", script_sha256=sha, script=script, failure=failure)
    state = "valid"
    try:
        if digest(script_path(root, provider).read_bytes()) != sha:
            state = "stale"
    except (ProviderError, OSError):
        state = "stale"
    return Snapshot(state, data, sha, script, value.get("refreshed_at"), value.get("seconds"), failure)


def _write(root: Path, provider: Provider, value: dict) -> str | None:
    folder, problem = _folder(root, create=True)
    if folder is None:
        return problem
    path = folder / snapshot_name(provider.template)
    if path.is_symlink():
        return _('the snapshot of {template} is a symbolic link: not written').format(template=provider.template)
    temporary = None
    try:
        handle, temporary = tempfile.mkstemp(prefix=".snapshot.", suffix=".tmp", dir=folder)  # O_EXCL, mode 0600
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as f:
            json.dump(value, f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.replace(temporary, path)
        temporary = None
    except OSError as e:
        return _('the snapshot of {template} cannot be written ({error})').format(template=provider.template, error=e)
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass
    return None


def remove(root: Path, template: str) -> bool:
    """Removes the snapshot of ``template`` (relative to the project); True when there was one."""
    folder, _problem = _folder(root, create=False)
    if folder is None:
        return False
    path = folder / snapshot_name(template)
    if not (path.is_file() or path.is_symlink()):
        return False
    path.unlink()  # a link is removed, never followed
    return True


# ---------------------------------------------------------------- a refresh
@dataclass
class Refresh:
    """What one refresh did. ``status``: ``ok``, ``exit`` (non-zero), ``json`` (not one JSON object),
    ``timeout``, ``too_large`` (output past the limit) or ``cancelled``."""

    status: str  # also ``start`` (php could not be started), ``changed`` (the script changed while it ran),
    message: str = ""  # ``not_kept`` (it succeeded, but its snapshot could not be written)
    exit_code: int | None = None
    seconds: float = 0.0
    stdout_bytes: int = 0
    stderr: str = ""
    stderr_bytes: int = 0
    kept: str | None = None  # a problem writing the snapshot

    @property
    def ok(self) -> bool:
        return self.status == "ok"


async def _run(argv: list[str], cwd: Path, env: dict, timeout: float) -> tuple[str, bytes, bytes, int, int | None]:
    """Runs ``argv``; reads both outputs while it runs, within their limits."""
    proc = await children.start(*argv, cwd=str(cwd), env=env, stdin=asyncio.subprocess.DEVNULL,
                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    out, err = bytearray(), bytearray()
    sizes = {"err": 0}
    status = "done"

    async def pump_out() -> None:
        nonlocal status
        assert proc.stdout is not None
        while chunk := await proc.stdout.read(65536):
            if len(out) + len(chunk) > STDOUT_MAX:
                status = "too_large"
                children.kill(proc)  # now, not once it has printed everything
                return
            out.extend(chunk)

    async def pump_err() -> None:
        assert proc.stderr is not None
        while chunk := await proc.stderr.read(65536):
            sizes["err"] += len(chunk)
            if len(err) < STDERR_KEPT:
                err.extend(chunk[: STDERR_KEPT - len(err)])

    try:
        async with asyncio.timeout(timeout):
            await asyncio.gather(pump_out(), pump_err(), proc.wait())
    except TimeoutError:
        status = "timeout"
    finally:
        if proc.returncode is None:  # a timeout, a cancellation, or output past the limit
            children.kill(proc)
            try:
                await asyncio.shield(proc.wait())
            except asyncio.CancelledError:
                pass
    return status, bytes(out), bytes(err), sizes["err"], proc.returncode


async def refresh(root: Path, provider: Provider, *, reviewed: str, php: str | None = None) -> Refresh:
    """Runs the provider once, which the user asked for and trusts; keeps its data as the snapshot.

    ``reviewed`` is the SHA-256 of the script as the user reviewed it (:func:`review`). Refuses
    (ProviderError) when the provider is not trusted, its script is not a file of the project or
    is no longer the reviewed one, or there is no php. A failure keeps the last valid data and
    records the failure. Cancelling it kills PHP and re-raises."""
    root = Path(root).resolve()
    if not trusted(root, provider):
        raise ProviderError(_('the provider of {template} is not trusted: nothing is run').format(template=provider.template))
    php = php or shutil.which("php")
    if not php:
        raise ProviderError(_('php not found in PATH'))
    script = script_path(root, provider)
    raw = script.read_bytes()  # just before PHP starts
    if digest(raw) != reviewed:
        raise ProviderError(_('{script} changed after it was reviewed: nothing is run; refresh again to see it').format(
            script=provider.php))
    env = {**os.environ, "DIVIDE_TEMPLATE": provider.template, "DIVIDE_DATA_PROVIDER": "1"}
    started = time.monotonic()
    try:
        status, out, err, err_bytes, code = await _run([php, *INI, str(script), *provider.args], root, env, provider.timeout)
    except asyncio.CancelledError:
        _record(root, provider, raw, Refresh("cancelled", _('cancelled'), seconds=time.monotonic() - started), None)
        raise
    except OSError as e:  # php could not be started (missing, not executable, out of resources)
        found = Refresh("start", _('php could not be started ({php}): {error}').format(php=php, error=e.strerror or e),
                        seconds=time.monotonic() - started)
        found.kept = _record(root, provider, raw, found, None)
        return found
    found = Refresh(status, exit_code=code, seconds=time.monotonic() - started, stdout_bytes=len(out),
                    stderr=err.decode("utf-8", errors="replace"), stderr_bytes=err_bytes)
    data = None
    try:
        after = digest(script_path(root, provider).read_bytes())
    except (ProviderError, OSError):
        after = None
    if after != reviewed:
        found.status, found.message = "changed", _('{script} changed while it ran: its output is not kept').format(
            script=provider.php)
    elif status == "timeout":
        found.message = _('the provider took longer than {seconds:g}s and was stopped').format(seconds=provider.timeout)
    elif status == "too_large":
        found.message = _('the provider printed more than {mb} MB and was stopped').format(mb=STDOUT_MAX // 1_000_000)
    elif code != 0:
        found.status, found.message = "exit", _('the provider ended with exit code {code}').format(code=code)
    else:
        try:
            value = strict_json(out.decode("utf-8"))
        except UnicodeDecodeError:
            found.status, found.message = "json", _('the provider printed text that is not UTF-8')
        except ValueError as e:
            line, column = getattr(e, "lineno", None), getattr(e, "colno", None)
            if line is None:  # NaN or Infinity: valid for Python, not JSON
                found.status, found.message = "json", _('the provider printed no valid JSON: {error}').format(error=e)
            else:
                found.status, found.message = "json", _('the provider printed no valid JSON: {error} (line {line}, column {column})').format(
                    error=getattr(e, "msg", str(e)), line=line, column=column)
        else:
            if isinstance(value, dict):
                found.status, data = "ok", value
            else:
                found.status, found.message = "json", _('the provider printed JSON that is not an object (the template\'s data)')
    found.kept = _record(root, provider, raw, found, data)
    if found.ok and found.kept:  # the data is not there for the next render: not a success
        found.status, found.message = "not_kept", found.kept
    return found


def _record(root: Path, provider: Provider, raw: bytes, done: Refresh, data: dict | None) -> str | None:
    """Writes the snapshot after a refresh: new data when it succeeded, else the failure beside the last valid data."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    text = raw.decode("utf-8", errors="replace") if len(raw) <= SCRIPT_KEPT else None
    diagnostics = {"at": now, "status": done.status, "message": done.message, "exit_code": done.exit_code,
                   "seconds": round(done.seconds, 3), "stdout_bytes": done.stdout_bytes,
                   "stderr_bytes": done.stderr_bytes}  # its text is shown, never kept on disk
    if data is not None:
        value = {"format": FORMAT, "version": VERSION, "template": provider.template,
                 "definition": provider.definition(), "definition_sha256": definition_sha256(provider),
                 "script_sha256": digest(raw), "script": text, "refreshed_at": now,
                 "seconds": round(done.seconds, 3), "last": diagnostics, "data": data}
        return _write(root, provider, value)
    previous, _problem = _load(root, provider)
    if previous is not None and previous.get("definition_sha256") == definition_sha256(provider):
        value = {**previous, "failure": diagnostics}
    else:  # no valid data to keep: the failure alone, for the diagnostics
        value = {"format": FORMAT, "version": VERSION, "template": provider.template,
                 "definition": provider.definition(), "definition_sha256": definition_sha256(provider),
                 "script_sha256": digest(raw), "script": text, "failure": diagnostics}
    return _write(root, provider, value)
