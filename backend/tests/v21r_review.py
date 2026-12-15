"""Local-only blinded review and separate automated scoring for Stage B."""

import secrets
import time
from hashlib import sha256
from pathlib import Path
from typing import Any

from tests import v21rc
from tests.v21_live import END, read_record, require, seal
from tests.v21_packets import MODELS, encode
from tests.v21_study import decode
from tests.v21r_cases import parse, score
from tests.v21r_live import STORE, approved, purge


def records(root: Path = STORE, *, stage_c: bool = False) -> list[dict[str, Any]]:
    purge(root)
    result = []
    for vendor, model in enumerate(MODELS):
        manifest = v21rc.approved(vendor) if stage_c else approved(vendor)
        for index, path in enumerate(sorted(root.glob(f"{vendor}-*.reserved"))):
            require(path.stem == f"{vendor}-{index:02}" and index < (9 if stage_c else 13))
            raw = path.read_bytes()
            receipt = decode(raw)
            row = read_record(path.with_suffix(".result"))
            name = row["name"]
            require(row["receipt"] == sha256(raw).hexdigest() and receipt["name"] == name)
            require(row["slot"] == receipt["slot"] == path.stem and receipt["model"] == model)
            require(receipt["sha256"] == sha256(manifest[name]).hexdigest())
            row.update(vendor=vendor, utc=receipt["utc"])
            if row["status"] == "valid":
                if time.time() >= min(receipt["utc"] + 604800, END + 6 * 86400 - 60):
                    row["expired"] = True
                    result.append(row)
                    continue
                draft = read_record(path.with_suffix(".draft"))
                require(draft["receipt"] == row["receipt"])
                row["proposal"] = (v21rc.parse if stage_c else parse)(
                    encode(draft["proposal"])
                ).model_dump(mode="json")
            result.append(row)
    return result


def assess(root: Path = STORE) -> list[dict[str, Any]]:
    rows = records(root)
    for row in rows:
        proposal = row.pop("proposal", None)
        decision = root / (row["slot"] + ".judgment")
        review = None
        if decision.exists():
            entry = read_record(decision)
            require(entry["receipt"] == row["receipt"] and type(entry["correct"]) is bool)
            review = entry["correct"]
        row["metrics"] = score(
            row["name"],
            encode(proposal) if proposal else None,
            review=review,
            owned=True,
            evidence=True,
        )
        if row.get("expired"):
            row["metrics"]["valid"] = True
            row["metrics"]["eligible"] = None
    return rows


def review(root: Path = STORE) -> None:
    """Run in a private non-transcribed terminal. Never log the displayed content."""
    rows = [r for r in records(root) if "proposal" in r]
    secrets.SystemRandom().shuffle(rows)
    questions = approved(0)
    print("Judge the user's meaning, including action, scope, subject, properties, order,")
    print("time, depth and references. Reject material inventions or omissions.")
    print("Terms are concepts or requested fields. Prior means a reference to earlier focus.")
    try:
        for row in rows:
            path = root / (row["slot"] + ".judgment")
            if path.exists():
                continue
            require(time.time() < min(row["utc"] + 604800, END + 6 * 86400 - 60))
            data = decode(questions[row["name"]])["contents"][0]["parts"][0]["text"]
            print(data, encode(row["proposal"]).decode(), sep="\n")
            choice = input("Meaning preserved? [y/n/s skip/q quit] ").strip().lower()
            if choice == "q":
                return
            if choice in ("y", "n"):
                seal(path, dict(receipt=row["receipt"], correct=choice == "y"))
        if rows and all((root / (r["slot"] + ".judgment")).exists() for r in rows):
            # Validate all bindings and retain numeric outcomes before removing proposals.
            for row in assess(root):
                path = root / (row["slot"] + ".scores")
                if not path.exists():
                    seal(path, row)
                require(read_record(path) == row)
            purge(root, complete=True)
            print("Review complete. Encrypted results saved and proposals removed.")
    finally:
        purge(root)


if __name__ == "__main__":
    review()
