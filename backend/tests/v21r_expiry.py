"""D-drive Stage B and C expiry backstop. No networking, decryption or scheduled system task."""

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

STORE = Path("D:/DevSecrets/Kundali/v21r-202612")
CUTOFF = datetime(2027, 1, 7, tzinfo=UTC).timestamp() - 60


def sweep(root: Path, now: float) -> float | None:
    if root.drive.upper() != "D:" or root.resolve(strict=True) != root:
        raise ValueError("Unexpected custody directory")
    pending = []
    for vendor in range(2):
        for index in range(13):
            stem = root / f"{vendor}-{index:02}"
            draft = stem.with_suffix(".draft")
            if not draft.exists():
                continue
            path = stem.with_suffix(".reserved")
            if path.resolve(strict=True) != path or draft.resolve(strict=True) != draft:
                raise ValueError("Unexpected custody file")
            receipt = json.loads(path.read_bytes())
            if receipt["slot"] != stem.name:
                raise ValueError("Receipt mismatch")
            expiry = min(receipt["utc"] + 604800, CUTOFF)
            if now >= expiry:
                draft.unlink(missing_ok=True)
                if draft.exists():
                    raise OSError("Expiry failed")
            else:
                pending.append(expiry)
    return min(pending, default=None)


if __name__ == "__main__":
    root = STORE.with_name("v21r-c-202612") if sys.argv[1:] == ["--stage-c"] else STORE
    while (due := sweep(root, time.time())) is not None:
        time.sleep(max(0, min(300, due - time.time())))
