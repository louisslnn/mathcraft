"""Verify imported evidence and frozen transfer packages without inference."""
import hashlib
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    manifest = json.loads((ROOT / "evidence/import-manifest.json").read_text())
    for name, expected in manifest["sha256"].items():
        if sha256((ROOT / name).read_bytes()) != expected:
            raise ValueError(f"Imported artifact changed: {name}")

    campaigns = {}
    for label, folder, pattern, count in [
        ("v1", "Benchmarking open weight models", "*benchmark-evidence.json", 4),
        ("v2", "evidence/v2", "*benchmark-v2-evidence.json", 3),
    ]:
        paths = sorted((ROOT / folder).glob(pattern))
        if len(paths) != count:
            raise ValueError(f"Expected {count} evidence bundles for {label}")
        models = set()
        for path in paths:
            data = json.loads(path.read_text())
            key = data["run"]["model"]["key"]
            rows = data["records"]
            if key in models or len(rows) != 25 or len({r["id"] for r in rows}) != 25:
                raise ValueError(f"Duplicate model or invalid first-attempt count: {path}")
            models.add(key)
        campaigns[label] = {"models": len(models), "first_attempts": len(paths) * 25}

    from benchmarks.mathcraft_v3.evaluation import load_evidence
    v3 = sorted((ROOT / "Benchmarking open weight models/benchmark-v3-observational/evidence").glob("*.json"))
    if len(v3) != 2:
        raise ValueError("Expected two completed v3 Stage A evidence bundles")
    for path in v3:
        data = load_evidence(path)
        if data["run"]["stage"] != "a-no-thinking" or not data["export"]["attempts_complete"]:
            raise ValueError(f"Unexpected or incomplete v3 campaign: {path}")
    campaigns["v3_stage_a"] = {"models": len(v3), "first_attempts": sum(len(load_evidence(p)["records"]) for p in v3)}

    packages = 0
    members = 0
    for checksum in (ROOT / "Benchmarking open weight models").rglob("SHA256SUMS"):
        for line in checksum.read_text().splitlines():
            if not line.strip():
                continue
            expected, name = line.split(maxsplit=1)
            archive = checksum.parent / name.lstrip("*")
            if sha256(archive.read_bytes()) != expected:
                raise ValueError(f"Transfer package checksum mismatch: {archive}")
            # Read members without extracting or executing archived code.
            with tarfile.open(archive) as package:
                member = package.extractfile("package-manifest.json")
                if member is None:
                    raise ValueError(f"Missing package manifest: {archive}")
                contents = json.load(member)
                for entry, digest in contents["sha256"].items():
                    payload = package.extractfile(entry)
                    if payload is None or sha256(payload.read()) != digest:
                        raise ValueError(f"Package member mismatch: {archive}: {entry}")
                    members += 1
            packages += 1
    print(json.dumps({"imported_files_verified": len(manifest["sha256"]),
                      "campaigns": campaigns, "packages_verified": packages,
                      "package_members_verified": members}, indent=2))


if __name__ == "__main__":
    main()
