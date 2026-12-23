"""Local task state; no account credentials are stored here."""
import json
import os
from pathlib import Path
import tempfile


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + path.name, dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def artifact_path(directory, relative_name):
    root = Path(directory).expanduser().resolve()
    name = Path(relative_name)
    if name.is_absolute():
        raise ValueError('产物必须在任务目录内')
    target = (root / name).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise ValueError('产物不能逃出任务目录') from None
    if target == root:
        raise ValueError('产物不能是任务目录本身')
    return target

from contextlib import contextmanager


@contextmanager
def job_lock(directory):
    root = Path(directory).expanduser().resolve()
    if root.exists():
        if not root.is_dir() or root.stat().st_mode & 0o777 != 0o700:
            raise ValueError('任务目录必须是权限为 0700 的私有目录')
    else:
        root.mkdir(parents=True, mode=0o700)
        root.chmod(0o700)
    lock = root / '.job.lock'
    try:
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise RuntimeError('任务锁已存在；不能并发执行，崩溃后请先检查进程') from None
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(str(os.getpid()))
        yield
    finally:
        lock.unlink()


import hashlib


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()
