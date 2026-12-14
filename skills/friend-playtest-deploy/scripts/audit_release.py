"""Read-only static release inventory; not a malware/complete-secret scanner."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat


ALLOWED = {
    ".html", ".css", ".js", ".mjs", ".json", ".png", ".jpg", ".jpeg",
    ".webp", ".gif", ".svg", ".ico", ".mp3", ".m4a", ".ogg", ".wav",
    ".mp4", ".webm", ".woff", ".woff2", ".ttf", ".otf", ".wasm",
    ".pck", ".data", ".bin", ".txt", ".xml", ".webmanifest",
}
PRIVATE_DIRS = {"node_modules", "recovery_archive", "backups", "saves", "private", "secrets"}
HOST_FILES = {"_headers", "_redirects"}


def linked(path):
    info = path.lstat()
    return path.is_symlink() or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def fail_on_walk_error(error):
    raise error


def audit(project, output):
    project = Path(project).resolve(strict=True)
    supplied = Path(os.path.abspath(output))
    for candidate in [supplied, *supplied.parents]:
        if linked(candidate):
            raise ValueError("Release path includes a symlink or reparse point")
    output = supplied.resolve(strict=True)
    if output == project or not output.is_relative_to(project) or not output.is_dir():
        raise ValueError("Output must be a dedicated directory strictly inside the project")
    if any(p.startswith(".") or p.lower() in PRIVATE_DIRS for p in output.relative_to(project).parts):
        raise ValueError("Output cannot be inside a hidden or private directory")
    findings = []
    files = []
    if not (output / "index.html").is_file() or not (output / "index.html").stat().st_size:
        findings.append({"path": "index.html", "reason": "missing entry page"})
    for directory, dirs, names in os.walk(output, followlinks=False, onerror=fail_on_walk_error):
        for name in list(dirs):
            child = Path(directory) / name
            private = name.lower() in PRIVATE_DIRS or name.startswith(".")
            reason = "linked directory" if linked(child) else "private directory" if private else None
            if reason:
                findings.append({"path": child.relative_to(output).as_posix(), "reason": reason})
                dirs.remove(name)
        for name in names:
            child = Path(directory) / name
            relative = child.relative_to(output).as_posix()
            if linked(child) or not child.is_file() or child.stat().st_nlink > 1:
                findings.append({"path": relative, "reason": "linked or special file"})
                continue
            lowered = name.lower()
            if lowered.startswith(".") or any(s in lowered for s in ("credential", "private-key", "secret", "id_rsa")):
                findings.append({"path": relative, "reason": "private-looking file name"})
            elif child.suffix.lower() not in ALLOWED and name not in HOST_FILES:
                findings.append({"path": relative, "reason": "file type requires review"})
            digest = hashlib.sha256()
            with child.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            files.append({"path": relative, "bytes": child.stat().st_size, "sha256": digest.hexdigest()})
    files.sort(key=lambda item: item["path"])
    identity = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    return {
        "passed": not findings,
        "fileCount": len(files),
        "totalBytes": sum(item["bytes"] for item in files),
        "treeSha256": hashlib.sha256(identity).hexdigest(),
        "largestFiles": sorted(files, key=lambda item: item["bytes"], reverse=True)[:5],
        "findings": findings,
        "scope": "Packaging paths/types only; content, secrets, hosting limits and gameplay require separate checks.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        result = audit(args.project, args.output)
    except (ValueError, OSError) as error:
        result = {"passed": False, "error": str(error)}
    print(json.dumps(result, ensure_ascii=True, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
