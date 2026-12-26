"""Small closed-file commit helper for workbook and presentation providers."""
import fcntl
import hashlib
import os
from pathlib import Path
import stat
import tempfile

from .documents import DocumentError, RevisionConflict


def commit_file(filename, expected_revision, suffix, writer):
    path = Path(filename).absolute()
    if path.suffix.lower()!=suffix or path.is_symlink():
        raise DocumentError('Unexpected file format or symlink')
    if not isinstance(expected_revision,str) or len(expected_revision)!=64:
        raise DocumentError('A SHA-256 expected_revision is required')
    pending, committed = None, False
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as stream:
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            info=os.fstat(stream.fileno())
            # A root runtime legitimately edits desktop documents owned by another uid.
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1
                    or (info.st_uid!=os.geteuid() and os.geteuid()!=0) or info.st_size>32*1024*1024):
                raise DocumentError('Expected a bounded, owned, single-link regular file')
            raw=stream.read()
            if hashlib.sha256(raw).hexdigest()!=expected_revision:
                raise RevisionConflict('File revision changed')
            lock=path.with_name(f'.~lock.{path.name}#')
            if lock.exists():raise DocumentError('Close the document before editing')
            handle,name=tempfile.mkstemp(prefix=f'.{path.name}.agentos-',suffix=suffix,dir=path.parent)
            os.close(handle);pending=Path(name)
            details=writer(raw,pending)
            os.chown(pending,info.st_uid,info.st_gid);os.chmod(pending,stat.S_IMODE(info.st_mode))
            for key in os.listxattr(stream.fileno()):os.setxattr(pending,key,os.getxattr(stream.fileno(),key))
            with pending.open('rb') as saved:os.fsync(saved.fileno())
            expected_after=hashlib.sha256(pending.read_bytes()).hexdigest()
            current=os.stat(path,follow_symlinks=False)
            if ((current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino) or
                    hashlib.sha256(path.read_bytes()).hexdigest()!=expected_revision or lock.exists()):
                raise RevisionConflict('File changed before commit')
            os.replace(pending,path);committed=True
            directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(directory)
            finally:os.close(directory)
            after=hashlib.sha256(path.read_bytes()).hexdigest()
            if after!=expected_after:raise DocumentError('Readback mismatch',mutation='unknown',verification='failed')
            return {'previous_revision':expected_revision,'revision':after,'mutation':'applied',
                    'verification':'passed',**details}
    except DocumentError:
        raise
    except OSError as exc:
        raise DocumentError(str(exc),mutation='applied' if committed else 'unchanged',
                            verification='failed' if committed else 'not_run') from exc
    finally:
        if pending is not None:pending.unlink(missing_ok=True)
