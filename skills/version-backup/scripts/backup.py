"""Local, chunk-deduplicated project snapshots. Python 3.12+."""
import argparse
from collections import Counter
from contextlib import closing, nullcontext
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import stat
import subprocess
import sys

BLOCK = 1024 * 1024
SKIP = {".teafox-backups", ".git", ".hg", ".svn", "node_modules", ".venv",
        "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache",
        ".godot", ".ssh", ".aws", ".gnupg", ".npmrc", ".pypirc", ".netrc",
        "id_rsa", "id_ed25519", "credentials.json", "secrets.json"}
SUFFIXES = (".pyc", ".pyo", ".key", ".pem", ".pfx", ".p12", ".kdbx")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def digest(data):
    return sha256(data).hexdigest()

def safe_parts(path):
    parts = path.split("/")
    for name in parts:
        require(name and name == name.rstrip(" .") and not PureWindowsPath(name).is_reserved()
                and not any(c in '\\:*?"<>|' or ord(c) < 32 for c in name),
                f"Unsafe or nonportable path: {path!r}")
    return parts

def linked(path):
    s = path.lstat()
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_file_attributes", 0)
                                         & stat.FILE_ATTRIBUTE_REPARSE_POINT)

def git_paths(root):
    if not os.path.lexists(root / ".git"):
        return None
    result = subprocess.run(["git", "-C", str(root), "ls-files", "--cached", "--others",
                             "--exclude-standard", "-z", "--", "."], check=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return {s.decode("utf-8") for s in result.stdout.split(b"\0") if s}

def inventory(root, patterns):
    allowed = git_paths(root)
    parents = None if allowed is None else {
        p.as_posix() for name in allowed for p in Path(name).parents}
    skipped = Counter()
    files = {}
    def walk(folder):
        for item in sorted(folder.iterdir()):
            rel = item.relative_to(root).as_posix()
            name = item.name.lower()
            if name in SKIP or name.endswith(SUFFIXES) or name == ".env" or (
                    name.startswith(".env.") and name not in {".env.example", ".env.sample"}):
                skipped["default"] += 1
            elif any(fnmatchcase(rel.casefold(), pat.casefold()) for pat in patterns):
                skipped["custom"] += 1
            elif linked(item):
                skipped["link"] += 1
            elif item.is_dir():
                if (item / ".git").exists():
                    skipped["nested_project"] += 1
                elif parents is None or rel in parents:
                    walk(item)
                else:
                    skipped["git_or_empty"] += 1
            elif allowed is not None and rel not in allowed:
                skipped["git_ignored"] += 1
            elif item.is_file():
                safe_parts(rel)
                s = item.stat()
                files[rel] = (s.st_size, s.st_mtime_ns, s.st_ino, stat.S_IMODE(s.st_mode))
            else:
                skipped["special"] += 1
    walk(root)
    return files, {"git": allowed is not None, "excluded_items": dict(skipped),
                   "extra_excludes": patterns}

def read_file(path, db=None):
    h = sha256()
    chunks = []
    with path.open("rb") as source:
        while block := source.read(BLOCK):
            h.update(block)
            key = digest(block)
            chunks.append(key)
            if db is not None:
                db.execute("INSERT OR IGNORE INTO chunks VALUES (?,?)", (key, block))
    return h.hexdigest(), chunks

def delta(before, after):
    return {"added": sorted(after.keys() - before.keys()),
            "removed": sorted(before.keys() - after.keys()),
            "modified": sorted(k for k in before.keys() & after.keys()
                               if before[k] != after[k])}

def load(db, number):
    if number == "latest":
        number = db.execute("SELECT max(id) FROM snapshots").fetchone()[0]
    row = db.execute("SELECT body,hash FROM snapshots WHERE id=?", (number,)).fetchone()
    require(row and digest(row[0]) == row[1], f"Missing or damaged snapshot {number}")
    data = json.loads(row[0])
    require(data["id"] == int(number) and data["format"] == 1, "Invalid snapshot metadata")
    for rel in data["files"]:
        safe_parts(rel)
    return data

def check(db, data, target=None):
    if target is not None:
        target.mkdir(exist_ok=False)
    for rel, meta in data["files"].items():
        h = sha256()
        size = 0
        dest = None
        if target is not None:
            dest = target.joinpath(*safe_parts(rel))
            dest.parent.mkdir(parents=True, exist_ok=True)
            require(dest.resolve().is_relative_to(target), "Destination escaped target")
        with (dest.open("xb") if dest else nullcontext()) as out:
            for key in meta["chunks"]:
                row = db.execute("SELECT content FROM chunks WHERE hash=?", (key,)).fetchone()
                require(row and digest(row[0]) == key, f"Missing or damaged content: {rel}")
                h.update(row[0])
                size += len(row[0])
                if out:
                    out.write(row[0])
        require(size == meta["size"] and h.hexdigest() == meta["hash"], f"Mismatch: {rel}")
        if dest:
            require(read_file(dest)[0] == meta["hash"], f"Restored data mismatch: {rel}")
            dest.chmod(meta["mode"] & 0o777)

def summary(data):
    return {k: v for k, v in data.items() if k not in {"files", "changes"}} | {
        "file_count": len(data["files"]),
        "changes": {k: len(v) for k, v in data["changes"].items()}}

def capture(db, root, args):
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS chunks(hash TEXT PRIMARY KEY, content BLOB NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY, body BLOB, hash TEXT)")
    last = db.execute("SELECT max(id) FROM snapshots").fetchone()[0]
    prev = load(db, last) if last else None
    if prev:
        require(Path(prev["project"]) == root, "Store belongs to a different project")
    files, scope = inventory(root, args.exclude)
    require(files, "No eligible files; no snapshot created")
    entries = {}
    n = db.total_changes
    for rel, (size, _, _, mode) in files.items():
        file_hash, keys = read_file(root / rel, db)
        entries[rel] = dict(hash=file_hash, size=size, chunks=keys, mode=mode)
    require(inventory(root, args.exclude)[0] == files, "Project changed during capture; retry when idle")
    number = (last or 0) + 1
    data = dict(format=1, id=number, project=str(root), label=args.label,
                created=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                files=entries, bytes=sum(v[0] for v in files.values()), scope=scope,
                new_chunks=db.total_changes-n,
                changes=delta(prev["files"] if prev else {}, entries))
    body = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
    db.execute("INSERT INTO snapshots VALUES (?,?,?)", (number, body, digest(body)))
    check(db, load(db, number))
    db.commit()
    return summary(data) | {"verified": True}

def run(args):
    root = args.project.resolve()
    require(root.name and ".teafox-backups" not in (p.lower() for p in root.parts),
            "Select one project directory")
    if args.action in ("preview", "save"):
        require(root.is_dir(), "Project directory does not exist")
    if args.action == "preview":
        files, scope = inventory(root, args.exclude)
        out = dict(file_count=len(files), bytes=sum(v[0] for v in files.values()), scope=scope)
        if args.paths:
            out["paths"] = sorted(files)
        return out
    store = args.store or root.parent / ".teafox-backups" / root.name
    store = store.absolute()
    require(store.resolve() == store and not store.is_relative_to(root),
            "Use a separate storage directory without links")
    require(not root.is_relative_to(store), "Backup directory cannot contain the project")
    dbfile = store / "snapshots.sqlite3"
    if args.action == "save" and not os.path.lexists(store):
        store.mkdir(mode=0o700, parents=True)
        (store / ".gitignore").write_text("*\n", encoding="ascii")
    require(store.is_dir(), "No such backup directory")
    if os.path.lexists(dbfile):
        require(dbfile.is_file() and not linked(dbfile) and dbfile.stat().st_nlink == 1,
                "Invalid backup file")
    else:
        require(args.action == "save" and not any(p.name != ".gitignore" for p in store.iterdir()),
                "Missing backup database or nonempty storage directory")
    mode = "rwc" if args.action == "save" else "ro"
    with closing(sqlite3.connect(dbfile.as_uri() + "?mode=" + mode, uri=True,
                                 isolation_level=None)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if args.action == "save":
            return capture(db, root, args) | {"store": str(store)}
        db.execute("BEGIN")
        def selected(version):
            data = load(db, version)
            require(Path(data["project"]) == root, "Store belongs to a different project")
            return data

        if args.action == "list":
            return [summary(selected(i)) for i, in db.execute("SELECT id FROM snapshots ORDER BY id DESC")]
        data = selected(args.version)
        if args.action == "diff":
            return delta(data["files"], selected(args.other)["files"])
        if args.action == "restore":
            target = args.to.absolute()
            require(target.resolve() == target and target.parent.is_dir()
                    and not target.is_relative_to(root) and not target.is_relative_to(store)
                    and not os.path.lexists(target), "Use a new folder outside project and store")
            check(db, data)
            check(db, data, target)
            return summary(data) | {"restored": str(target), "verified": True}
        check(db, data)
        return summary(data) | {"verified": True}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--store", type=Path, help="Dedicated backup directory outside project")
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("preview", "save", "list", "verify", "diff", "restore"):
        p = sub.add_parser(name)
        if name in ("save", "preview"):
            p.add_argument("--exclude", action="append", default=[])
        if name == "preview":
            p.add_argument("--paths", action="store_true")
        if name == "save":
            p.add_argument("--label", required=True)
        if name in ("verify", "restore", "diff"):
            p.add_argument("version", help="Numeric version or latest")
        if name == "diff":
            p.add_argument("other")
        if name == "restore":
            p.add_argument("--to", type=Path, required=True)
    try:
        print(json.dumps(run(parser.parse_args()), ensure_ascii=True))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Backup operation failed: {exc}\n")

if __name__ == "__main__":
    main()
