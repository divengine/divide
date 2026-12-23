"""What a run changed in an output folder (H2): a look at the folder before and after, compared (UI-independent).

A generator writes its files into a folder that is often out of Git (``build/`` in ``.gitignore``), so Git
cannot say what a generation changed. divide looks at the folder the user names before the run and again
after it, and compares the two looks: files **added**, **changed** and **deleted**, and the lines that
changed, as a diff in Git's format that the Git viewer's diff window shows. Git is not needed.

The folder is one of the project's: by default the one in ``.div/outputs.json``::

    {"folder": "build"}

(a path relative to the project, with ``/``), or another given for a run (the Run Flow dialog).

What this observes, and nothing more: the difference between two looks at a folder. It does not say which
program wrote a file (anything running at the same time may have), and it never writes, reverts or
deletes anything in the folder: the looks are kept in memory, for the session.

**Approved output** (H3): an approved folder, one of the project's too, holds the output a person accepted
(``"approved"`` in ``.div/outputs.json``, or another given for a run). After a run the output folder is
compared with it: files not approved yet, files that differ, approved files the run did not write. Only
when asked (Run > Accept output as approved, after a confirmation) does divide write there: it makes the
approved folder what the run wrote, and nothing else. It refuses when either folder changed since the
comparison, when a file to accept is a symbolic link, could not be read or was not looked at (the file
limit), and it never writes through a link. The approved folder must not overlap the output folder.

Limits, so a large folder cannot exhaust memory: at most :data:`MAX_FILES` files are looked at; a file's
content is kept to show its lines only up to :data:`KEEP_FILE` bytes, and :data:`KEEP_TOTAL` in all;
beyond that a file is compared by its SHA-256 and shown without lines. Symbolic links are not followed:
a link is compared by where it points. Only regular files are read (never a FIFO or a device).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path

from divide.i18n import _

FILE = Path(".div") / "outputs.json"
MAX_FILES = 5000
KEEP_FILE = 1024 * 1024
KEEP_TOTAL = 32 * 1024 * 1024


# ---------------------------------------------------------------- the folder
def project_default(root: Path, key: str = "folder") -> str:
    """The output folder of ``.div/outputs.json`` (``key`` "approved": the approved one), as written there;
    "" when there is none or it cannot be read."""
    path = root / FILE
    try:
        if path.is_symlink() or not path.is_file():
            return ""
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return ""
    folder = data.get(key) if isinstance(data, dict) else None
    return folder.strip() if isinstance(folder, str) else ""


def check_folder(root: Path, text: str) -> tuple[Path | None, str | None]:
    """The output folder ``text`` names (relative to the project, or absolute), resolved; or why it cannot be
    one. Empty: (None, None), nothing to compare. It must be inside the project (also after following
    links), not the project itself and not in ``.div``; it need not exist yet (a first generation makes it)."""
    text = text.strip()
    if not text:
        return None, None
    project = root.resolve()
    given = Path(text).expanduser()
    folder = (given if given.is_absolute() else project / given).resolve()
    if not folder.is_relative_to(project):
        return None, _('The output folder must be inside the project: {path}').format(path=text)
    if folder == project:
        return None, _('The output folder cannot be the whole project: name the folder the run writes to')
    if folder.is_relative_to(project / ".div"):
        return None, _("The output folder cannot be in .div: that is divide's own")
    if folder.exists() and not folder.is_dir():
        return None, _('The output folder is not a folder: {path}').format(path=text)
    return folder, None


def check_approved(root: Path, text: str, output: Path | None) -> tuple[Path | None, str | None]:
    """The approved folder ``text`` names, resolved, or why it cannot be one: as an output folder, and
    besides there must be an output folder to compare with it, and neither may hold the other."""
    text = text.strip()
    if not text:
        return None, None
    project = root.resolve()
    given = Path(text).expanduser()
    folder = (given if given.is_absolute() else project / given).resolve()
    if not folder.is_relative_to(project):
        return None, _('The approved folder must be inside the project: {path}').format(path=text)
    if folder == project:
        return None, _('The approved folder cannot be the whole project')
    if folder.is_relative_to(project / ".div"):
        return None, _("The approved folder cannot be in .div: that is divide's own")
    if folder.exists() and not folder.is_dir():
        return None, _('The approved folder is not a folder: {path}').format(path=text)
    if output is None:
        return None, _('An approved folder needs an output folder to compare with it')
    if folder.is_relative_to(output) or output.is_relative_to(folder):
        return None, _('The approved folder and the output folder cannot hold one another: {path}').format(path=text)
    return folder, None


# ---------------------------------------------------------------- looking at it
@dataclass(frozen=True)
class Entry:
    """A file (or a link) as it was seen."""

    kind: str  # "file" | "link"
    size: int = 0
    digest: str | None = None  # SHA-256 of a file; where a link points; None: it could not be read
    data: bytes | None = None  # the content, when kept (within the limits)


@dataclass
class Snapshot:
    """A look at a folder: its files by path (relative to it, with ``/``)."""

    folder: Path
    entries: dict[str, Entry] = field(default_factory=dict)
    complete: bool = True  # False: more than MAX_FILES files, the rest not looked at


def snapshot(folder: Path) -> Snapshot:
    """Look at ``folder`` (absent: an empty look). Never follows a link, never reads what is not a regular file."""
    look = Snapshot(folder)
    if not folder.is_dir():
        return look
    kept = 0
    for current, dirs, files in os.walk(folder, followlinks=False):
        dirs.sort()
        names = sorted(files) + [d for d in dirs if os.path.islink(os.path.join(current, d))]
        for name in sorted(names):
            path = os.path.join(current, name)
            rel = Path(os.path.relpath(path, folder)).as_posix()
            if len(look.entries) >= MAX_FILES:
                look.complete = False
                return look
            try:
                info = os.lstat(path)
                if stat.S_ISLNK(info.st_mode):
                    look.entries[rel] = Entry("link", digest=os.readlink(path))
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                look.entries[rel] = Entry("file")
                continue
            keep = len(data) <= KEEP_FILE and kept + len(data) <= KEEP_TOTAL
            kept += len(data) if keep else 0
            look.entries[rel] = Entry("file", len(data), hashlib.sha256(data).hexdigest(), data if keep else None)
    return look


# ---------------------------------------------------------------- comparing
@dataclass
class Changes:
    """What differs between two looks at a folder."""

    folder: Path
    shown: str  # the folder as the user reads it (relative to the project)
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    unchanged: int = 0
    complete: bool = True
    before: Snapshot | None = None
    after: Snapshot | None = None

    @property
    def any(self) -> bool:
        return bool(self.added or self.changed or self.deleted)

    def paths(self) -> list[tuple[str, str]]:
        """(mark, path) in path order: ``+`` added, ``M`` changed, ``-`` deleted."""
        marks = {**{p: "+" for p in self.added}, **{p: "M" for p in self.changed}, **{p: "-" for p in self.deleted}}
        return [(marks[p], p) for p in sorted(marks)]


def _same(old: Entry, new: Entry) -> bool:
    return old.kind == new.kind and old.digest is not None and old.digest == new.digest


def compare(before: Snapshot, after: Snapshot, shown: str) -> Changes:
    changes = Changes(after.folder, shown, complete=before.complete and after.complete, before=before, after=after)
    for path in sorted(set(before.entries) | set(after.entries)):
        old, new = before.entries.get(path), after.entries.get(path)
        if old is None:
            changes.added.append(path)
        elif new is None:
            changes.deleted.append(path)
        elif _same(old, new):
            changes.unchanged += 1
        else:
            changes.changed.append(path)
    return changes


def summary(changes: Changes) -> str:
    """``2 new, 1 changed, 1 deleted, 14 unchanged``."""
    return _('{added} new, {changed} changed, {deleted} deleted, {unchanged} unchanged').format(
        added=len(changes.added), changed=len(changes.changed), deleted=len(changes.deleted), unchanged=changes.unchanged)


def _text(entry: Entry | None) -> list[str] | None:
    """The lines of what was seen, or None when there are none to show (binary, too large, unreadable)."""
    if entry is None:
        return []
    if entry.kind == "link":
        return [_('(symbolic link to {target})').format(target=entry.digest)]
    if entry.data is None:
        return None
    try:
        text = entry.data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if "\0" in text else text.splitlines()


def diff_text(changes: Changes, prefix: str = "") -> str:
    """The changes as Git's unified diff (``turboframe.git.parse_diff`` reads it): paths are ``prefix/path``
    (the folder, relative to the project, so a line opens its file)."""
    assert changes.before is not None and changes.after is not None
    out: list[str] = []
    for mark, path in changes.paths():
        name = f"{prefix.rstrip('/')}/{path}" if prefix else path
        old, new = changes.before.entries.get(path), changes.after.entries.get(path)
        out.append(f"diff --git a/{name} b/{name}")
        if mark == "+":
            out.append("new file mode 100644")
        elif mark == "-":
            out.append("deleted file mode 100644")
        a = "/dev/null" if old is None else f"a/{name}"
        b = "/dev/null" if new is None else f"b/{name}"
        old_lines, new_lines = _text(old), _text(new)
        if old_lines is None or new_lines is None:
            out.append(f"Binary files {a} and {b} differ")
            continue
        out += [f"--- {a}", f"+++ {b}"]
        hunks = list(difflib.unified_diff(old_lines, new_lines, n=3, lineterm=""))
        out += hunks[2:]  # without difflib's own --- and +++ lines
    return "\n".join(out) + ("\n" if out else "")


# ---------------------------------------------------------------- approved output (H3)
@dataclass
class Approval:
    """The output folder compared with the approved one: ``changes.before`` is the approved folder's look,
    ``changes.after`` the output's; added: not approved yet, changed: differ, deleted: approved, not written."""

    approved: Path
    shown: str  # the approved folder as the user reads it
    changes: Changes


def approval_summary(approval: Approval) -> str:
    """``1 not approved yet, 2 differ, 1 missing, 14 as approved``."""
    c = approval.changes
    return _('{added} not approved yet, {changed} differ, {deleted} missing, {unchanged} as approved').format(
        added=len(c.added), changed=len(c.changed), deleted=len(c.deleted), unchanged=c.unchanged)


def twice_summary(changes: Changes) -> str:
    """Two runs' outputs compared (F3b; ``changes.before`` is the first run's look): ``1 only in the second run,
    2 differ, 0 only in the first, 14 the same``."""
    return _('{added} only in the second run, {changed} differ, {deleted} only in the first, {unchanged} the same').format(
        added=len(changes.added), changed=len(changes.changed), deleted=len(changes.deleted), unchanged=changes.unchanged)


class AcceptError(Exception):
    """Why the output cannot be accepted (nothing was written)."""


def _same_look(a: Snapshot, b: Snapshot) -> bool:
    return a.complete and b.complete and {p: (e.kind, e.digest) for p, e in a.entries.items()} == {
        p: (e.kind, e.digest) for p, e in b.entries.items()}


def _inside(path: Path, folder: Path) -> bool:
    """``path``'s nearest existing folder, links followed, is ``folder`` or under it, so nothing is written
    or deleted through a link (``path`` itself may be a link: it is replaced or deleted, not followed)."""
    parent = path.parent
    while not parent.exists() and parent != folder:
        parent = parent.parent
    if not parent.exists():
        return True  # the folder itself is made (it was checked to be inside the project)
    return parent.resolve().is_relative_to(folder.resolve())


def accept(approval: Approval) -> tuple[int, int]:
    """Make the approved folder what the output folder held when compared: write the files not approved yet
    and those that differ, delete the approved files the run did not write. Returns (written, deleted).

    Raises :class:`AcceptError`, before writing anything, when the comparison is incomplete, when either
    folder changed since, or when a file to accept is a symbolic link or could not be read."""
    changes = approval.changes
    approved_look, output_look = changes.before, changes.after
    assert approved_look is not None and output_look is not None
    if not changes.complete:
        raise AcceptError(_('Only the first {n} files were looked at: nothing accepted').format(n=MAX_FILES))
    for path in changes.added + changes.changed:
        entry = output_look.entries[path]
        if entry.kind == "link":
            raise AcceptError(_('{path} is a symbolic link: links are not accepted, nothing was').format(path=path))
        if entry.digest is None:
            raise AcceptError(_('{path} could not be read: nothing accepted').format(path=path))
    if not _same_look(snapshot(approval.approved), approved_look) or not _same_look(snapshot(output_look.folder), output_look):
        raise AcceptError(_('The folders changed since they were compared: run the Flow again, then accept'))
    approved = approval.approved
    for path in changes.added + changes.changed + changes.deleted:
        if not _inside(approved / path, approved):
            raise AcceptError(_('{path} is under a symbolic link in the approved folder: nothing accepted').format(path=path))
    approved.mkdir(parents=True, exist_ok=True)
    written = deleted = 0
    # deletes first: a path that is a folder on one side and a file on the other
    for path in changes.deleted:
        target = approved / path
        if target.is_symlink() or target.is_file():
            target.unlink()
            deleted += 1
        parent = target.parent
        while parent != approved and parent.is_relative_to(approved):
            try:
                parent.rmdir()  # only when empty
            except OSError:
                break
            parent = parent.parent
    for path in changes.added + changes.changed:
        source, target = output_look.folder / path, approved / path
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != output_look.entries[path].digest:
            raise AcceptError(_('{path} changed while accepting: run the Flow again').format(path=path))
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            target.unlink()
        temporary = target.with_name(target.name + ".divide-accept")
        temporary.write_bytes(data)
        os.replace(temporary, target)
        written += 1
    return written, deleted
