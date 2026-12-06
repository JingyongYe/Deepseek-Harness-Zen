"""Bounded edits to closed, locally owned DOCX documents on Linux.

The application owns document semantics. This module has no model, evaluator,
task-ID, network or workspace-layout dependency. ZIP-part preservation follows
the existing native Office implementation, with explicit revision checking.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import fcntl
import hashlib
import io
import os
from pathlib import Path
import stat
import tempfile
import zipfile

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
MAIN = "word/document.xml"
MAX_BYTES = 32 * 1024 * 1024
MAX_EXPANDED_BYTES = 128 * 1024 * 1024


class DocumentError(RuntimeError):
    """A failed operation, including its possible mutation state."""

    def __init__(self, message, *, mutation="unchanged", verification="not_run"):
        super().__init__(message)
        self.mutation = mutation
        self.verification = verification


class RevisionConflict(DocumentError):
    """The operation was planned against a different file revision."""


@dataclass(frozen=True)
class DocumentRef:
    path: str
    revision: str
    table_rows: tuple[int, ...]

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class EditResult:
    document: DocumentRef
    previous_revision: str
    table_index: int
    rows_before: int
    rows_after: int
    mutation: str = "applied"
    verification: str = "passed"

    def to_dict(self):
        return asdict(self)


def _path(value):
    path = Path(value).expanduser().absolute()
    if path.is_symlink() or path.suffix.lower() != ".docx":
        raise DocumentError("Expected a regular DOCX path, not a symlink")
    return path.resolve(strict=True)


def _read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
            raise DocumentError("Expected a regular document of at most 32 MiB")
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise DocumentError("Document exceeds the read limit")
    return raw, info


def _load(raw):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            names = [item.filename for item in entries]
            if (len(names) != len(set(names)) or len(names) > 4096
                    or sum(item.file_size for item in entries) > MAX_EXPANDED_BYTES):
                raise DocumentError("Duplicate or oversized ZIP entries")
            if any(name.startswith("_xmlsignatures/") for name in names):
                raise DocumentError("Editing signed packages is unsupported")
            xml = archive.read(MAIN)
        parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
        root = etree.fromstring(xml, parser)
        if root.getroottree().docinfo.doctype:
            raise DocumentError("DTD-bearing documents are unsupported")
        if root.tag != f"{{{W}}}document" or root.find("w:body", NS) is None:
            raise DocumentError("The package has no supported Word document body")
        return root
    except (zipfile.BadZipFile, KeyError, etree.XMLSyntaxError) as exc:
        raise DocumentError("Invalid DOCX package") from exc


def _tables(root):
    return root.find("w:body", NS).findall("w:tbl", NS)


def _ref(path, raw, root):
    return DocumentRef(str(path), hashlib.sha256(raw).hexdigest(),
                       tuple(len(table.findall("w:tr", NS)) for table in _tables(root)))


def inspect_document(filename) -> DocumentRef:
    """Read the exact file revision and counts of top-level table rows."""
    path = _path(filename)
    raw, _ = _read(path)
    return _ref(path, raw, _load(raw))


def _commit_edit(filename, *, expected_revision: str, transform):
    """Commit one bounded XML transformation with revision and readback checks.

    Requires a closed document owned by this user, with no hard links. A stale
    revision or LibreOffice lock refuses the edit. flock coordinates cooperating
    users of this component; arbitrary external writers are outside the guarantee.
    """
    if (not isinstance(expected_revision, str) or len(expected_revision) != 64
            or any(c not in "0123456789abcdef" for c in expected_revision)):
        raise DocumentError("A SHA-256 expected_revision from inspection is required")
    path = _path(filename)
    lock = path.with_name(f".~lock.{path.name}#")
    pending = None
    committed = False
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source:
            try:
                fcntl.flock(source.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise DocumentError("Another component operation holds the document") from exc
            raw, original = _read(path)
            locked = os.fstat(source.fileno())
            if (original.st_dev, original.st_ino) != (locked.st_dev, locked.st_ino):
                raise RevisionConflict("Document was replaced while acquiring its lock")
            if (original.st_uid != os.geteuid() and os.geteuid() != 0) or original.st_nlink != 1:
                raise DocumentError("Edit requires a document owned by this user without hard links")
            if lock.exists():
                raise DocumentError("Close the document in LibreOffice before editing")
            root = _load(raw)
            before = _ref(path, raw, root)
            if before.revision != expected_revision:
                raise RevisionConflict("Document revision changed; inspect and replan")
            changes, details = transform(raw, root)
            handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.agentos-", dir=path.parent)
            pending = Path(temporary)
            with os.fdopen(handle, "wb") as output:
                os.fchown(output.fileno(), original.st_uid, original.st_gid)
                os.fchmod(output.fileno(), stat.S_IMODE(original.st_mode))
                for name in os.listxattr(source.fileno()):
                    os.setxattr(output.fileno(), name, os.getxattr(source.fileno(), name))
                with zipfile.ZipFile(io.BytesIO(raw)) as old, zipfile.ZipFile(output, "w") as new:
                    new.comment = old.comment
                    for entry in old.infolist():
                        new.writestr(entry, changes.get(entry.filename, old.read(entry.filename)))
                output.flush()
                os.fsync(output.fileno())
            staged, _ = _read(pending)
            expected_after = _ref(path, staged, _load(staged))
            current, current_info = _read(path)
            if (hashlib.sha256(current).hexdigest() != expected_revision or lock.exists()
                    or (current_info.st_dev, current_info.st_ino) != (original.st_dev, original.st_ino)):
                raise RevisionConflict("Document changed before commit")
            os.replace(pending, path)
            committed = True
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
            after = inspect_document(path)
            if after != expected_after:
                raise DocumentError("Committed document changed before readback",
                                    mutation="unknown", verification="failed")
            return before, after, details
    except DocumentError as exc:
        if committed and exc.mutation == "unchanged":
            raise DocumentError(str(exc), mutation="unknown", verification="failed") from exc
        raise
    except OSError as exc:
        raise DocumentError(str(exc), mutation="applied" if committed else "unchanged",
                            verification="failed" if committed else "not_run") from exc
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def remove_last_row(filename, *, expected_revision: str) -> EditResult:
    """Remove the last direct row of the final supported top-level table."""
    def transform(raw, root):
        tables = _tables(root)
        if not tables:
            raise DocumentError("Document has no top-level table")
        target = tables[-1]
        rows = target.findall("w:tr", NS)
        if len(rows) < 2:
            raise DocumentError("Removing the only row is unsupported")
        unsupported = "descendant::w:tbl|.//w:vMerge|.//w:gridSpan|.//w:ins|.//w:del|.//w:moveFrom|.//w:moveTo"
        if target.xpath(unsupported, namespaces=NS):
            raise DocumentError("Nested, merged or tracked-change tables are unsupported")
        target.remove(rows[-1])
        return {MAIN: etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)}, (len(tables)-1, len(rows))
    before, after, (index, count) = _commit_edit(filename, expected_revision=expected_revision, transform=transform)
    return EditResult(after, before.revision, index, count, count-1)
