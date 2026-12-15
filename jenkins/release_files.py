"""Native Linux release state. Lock the directory itself, including for read-only checks."""
import os
import re
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path

from publish import require


def inspect_path(path, directory=False, private=False, owner=None):
    info = path.lstat()
    expected = os.geteuid() if owner is None else owner
    valid_type = stat.S_ISDIR(info.st_mode) if directory else (
        stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    require(valid_type and info.st_uid == expected and not info.st_mode & 0o022,
            f"Unsafe type, owner or permissions: {path}")
    if private:
        require(info.st_gid == os.getegid() and stat.S_IMODE(info.st_mode) == (0o700 if directory else 0o600),
                f"Expected private Jenkins state: {path}")


def ancestors(path, owner):
    require(path.is_absolute() and ".." not in path.parts, "Expected absolute state path")
    for parent in reversed(path.parents):
        info = parent.lstat()
        # A private temporary tree under root's sticky /tmp is safe for isolated tests.
        sticky = info.st_uid == 0 and info.st_mode & stat.S_ISVTX
        require(stat.S_ISDIR(info.st_mode) and info.st_uid in (0, owner) and
                (sticky or not info.st_mode & 0o022), f"Unsafe parent: {parent}")


def validate_tree(state):
    for name in ("true", "false", "infra-start"):
        path = state / name
        if os.path.lexists(path):
            inspect_path(path)
    root = state / "releases"
    if not os.path.lexists(root):
        return
    inspect_path(root, True, True)
    for path in root.iterdir():
        if path.name in {"current.json", "transaction.json"}:
            inspect_path(path, private=True)
            continue
        require(path.name in {"published", "pending", "recoveries"}, "Unexpected state entry")
        inspect_path(path, True, True)
        for entry in path.iterdir():
            if path.name != "published":
                require(re.fullmatch(r"[1-9][0-9]*\.json", entry.name), "Unexpected record name")
                inspect_path(entry, private=True)
                continue
            require(re.fullmatch("[0-9a-f]{64}", entry.name), "Unexpected history directory")
            inspect_path(entry, True, True)
            for item in entry.iterdir():
                require(item.name in {"release-manifest.json", "release-manifest.sha256",
                                      "verification.json", "selection.json", "release.jsonl"},
                        "Unexpected release artifact")
                inspect_path(item, private=True)


@contextmanager
def locked(state, *, readonly=False):
    import fcntl
    ancestors(state, os.geteuid())
    inspect_path(state, True)
    fd = os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        mode = fcntl.LOCK_SH if readonly else fcntl.LOCK_EX
        fcntl.flock(fd, mode | fcntl.LOCK_NB)
        require(os.path.samestat(os.fstat(fd), state.lstat()), "State directory replaced")
        validate_tree(state)
        yield
    finally:
        os.close(fd)


def sync_dir(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def mkdir(directory):
    if not os.path.lexists(directory):
        mkdir(directory.parent)
        directory.mkdir(mode=0o700)
        sync_dir(directory.parent)
    require(stat.S_ISDIR(directory.lstat().st_mode), "Invalid output directory")


def atomic(path, data):
    mkdir(path.parent)
    if os.path.lexists(path):
        inspect_path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(name, path)
            sync_dir(path.parent)
        finally:
            name.unlink(missing_ok=True)


def remove_record(path):
    path.unlink(missing_ok=True)
    sync_dir(path.parent)
