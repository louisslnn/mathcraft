from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import ssl
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        name = f.name
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(name, path)


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(canonical(row) + "\n")


def read_jsonl(path, repair_tail=False):
    path = Path(path)
    if not path.exists():
        return []
    data = path.read_bytes()
    rows, offset = [], 0
    lines = data.splitlines(keepends=True)
    for i, line in enumerate(lines):
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("JSONL records must be objects")
        except (ValueError, UnicodeDecodeError):
            if repair_tail and i == len(lines) - 1 and not line.endswith(b"\n"):
                backup = path.with_suffix(path.suffix + ".partial")
                if backup.exists():
                    raise ValueError(
                        f"Preserve existing {backup} before another repair"
                    )
                backup.write_bytes(data[offset:])
                path.write_bytes(data[:offset])
                break
            raise ValueError(f"Invalid record at {path}:{i + 1}")
        rows.append(row)
        offset += len(line)
    # A complete JSON record without its newline is retained and terminated.
    if (
        repair_tail
        and rows
        and path.read_bytes()
        and not path.read_bytes().endswith(b"\n")
    ):
        with path.open("ab") as f:
            f.write(b"\n")
    return rows


@contextlib.contextmanager
def exclusive_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"Another process owns {path}")
        yield


def fetch(url, path):
    """TLS verification stays enabled, including on macOS framework Python."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cert = os.environ.get("SSL_CERT_FILE")
    if not cert and Path("/etc/ssl/cert.pem").exists():
        cert = "/etc/ssl/cert.pem"
    context = ssl.create_default_context(cafile=cert)
    with urllib.request.urlopen(url, context=context, timeout=90) as response:
        body = response.read()
    temp = path.with_suffix(path.suffix + ".download")
    temp.write_bytes(body)
    os.replace(temp, path)
    return path


def protocol():
    return read_json(ROOT / "config/protocol.json")


def models():
    return {m["key"]: m for m in read_json(ROOT / "config/models.json")["models"]}


def audit_briefs():
    briefs = read_json(ROOT / "config/briefs.json")
    rng = random.Random(protocol()["seed"])
    return [
        rng.choice([b["id"] for b in briefs if b["grade"] in grades])
        for grades in [(1, 2, 3), (4,), (5,)]
    ]


def source_fingerprint():
    files = (
        sorted(ROOT.glob("*.py"))
        + sorted((ROOT / "config").glob("*.json"))
        + sorted((ROOT / "narval").glob("*.sh"))
        + sorted(ROOT.glob("requirements-*.txt"))
    )
    checker = REPO / "backend/api/services/sympy_validator.py"
    files.append(checker)
    return digest(
        {
            str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files
        }
    )
