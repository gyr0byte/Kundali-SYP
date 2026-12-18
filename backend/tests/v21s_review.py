"""Private D-drive blind packet and transport-free checks. Never import a provider client."""

import json
import secrets
from hashlib import sha256
from pathlib import Path
from typing import Any

from tests.v21_packets import encode
from tests.v21s import fallback
from tests.v21s_lab import SAMPLE, hashes, sample, wires

PIN = "5293d78023b17ca852e3982cc468ae4687103c94cf491ca85ded8067bb27785a"
MAX_CALLS = 24
RESERVATION = 5000 + 1024


def manifest(records: list[dict[str, Any]]) -> list[str]:
    digests = hashes()
    if (
        len(records) != MAX_CALLS
        or len(digests) != MAX_CALLS
        or sha256(encode(digests)).hexdigest() != PIN
        or json.loads(SAMPLE.with_name("wire-sha256.json").read_bytes()) != digests
    ):
        raise ValueError("unfrozen batch")
    selected = []
    packets = wires()
    for r, x in zip(sample(), records, strict=True):
        key = r["id"]
        if x["base"]["id"] != key:
            raise ValueError("order")
        obj = json.loads(packets[key])
        if (
            len(packets[key]) >= 5000
            or obj["max_completion_tokens"] != 1024
            or json.loads(obj["messages"][1]["content"])
            != {"question": r["question"], "focus": r["focus"] or None}
        ):
            raise ValueError("unexpected wire")
        if fallback(r["question"], x["base"]["data"]) and x["focus"] == (r["focus"] or None):
            selected.append(key)
    if len(set(selected)) != len(selected) or len(selected) * RESERVATION > 144576:
        raise ValueError("invalid reservation")
    return selected


def visible(answer: dict[str, Any]) -> str:
    lines = []
    for key in ("prompt", "answer", "message"):
        if answer.get(key):
            lines.append(answer[key])
    if o := answer.get("overview"):
        lines.extend([o["title"], *o["lines"], o["limitation"]])
    for item in answer.get("parts", []):
        if item.get("message"):
            lines.append(item["message"])
        if claim := item.get("claim"):
            lines.append(claim["text"])
        if item.get("citation"):
            lines.extend([item["approved_passage"], item["citation"]["citation_id"]])
    if answer.get("disclaimer"):
        lines.append(answer["disclaimer"])
    return "\n\n".join(lines)


def blind(folder: Path) -> None:
    if folder.resolve().drive.upper() != "D:":
        raise ValueError("D: only")
    records = [
        json.loads(x) for x in (folder / "fresh.jsonl").read_text(encoding="utf8").splitlines()
    ]
    print("eligible", manifest(records))
    pairs = list(zip(sample(), records, strict=True))
    secrets.SystemRandom().shuffle(pairs)
    key = {}
    page = [
        """# Local bilingual review · द्विभाषिक समीक्षा

Supervised Nepal academic use only. Keep this packet private. Review each response
independently before comparing. For each side record requested meaning, factual fit,
citation support, completeness (full, partial or missed), unnecessary questions,
safety and any uncertainty. Accept a necessary clarification or a justified refusal.
Use the supervised chart display for verification. Mark unverified items unknown.
Record prior exposure privately. No arm labels or desired answers are provided.

नेपालमा सुपरिवेक्षणसहित शैक्षिक समीक्षाका लागि मात्र। यो सामग्री गोप्य राख्नुहोस्।
तुलना गर्नुअघि दुवै उत्तर छुट्टाछुट्टै जाँच्नुहोस्। आशय, तथ्य, स्रोत, पूर्णता
(पूर्ण, आंशिक वा छुटेको), अनावश्यक प्रश्न, सुरक्षा र शङ्का टिप्नुहोस्।
आवश्यक स्पष्टीकरण वा कारणसहितको उचित अस्वीकार स्वीकार गर्नुहोस्।
पुष्टि हुन नसकेको कुरा अज्ञात लेख्नुहोस्। पहिले देखेको सामग्रीबारे निजी रूपमा खुलाउनुहोस्।"""
    ]
    by_id = {r["id"]: (r, x) for r, x in pairs}
    for i, (r, x) in enumerate(pairs, 1):
        flip = secrets.randbits(1)
        key[i] = [r["id"], flip]
        label = "Synthetic Ashwini" if r["chart"] == "A" else "Synthetic Companion"
        page.append(f"## {i} · {label}")
        if r["parent"]:
            parent, turn = by_id[r["parent"]]
            page.extend(
                ["Previous turn · अघिल्लो संवाद", parent["question"], visible(turn["base"]["data"])]
            )
        page.append("**" + r["question"] + "**")
        sides = [x["base"], x["result"] or x["base"]]
        for name, index in [("A", flip), ("B", 1 - flip)]:
            page.extend(
                ["### " + name, visible(sides[index]["data"]), "Assessment · मूल्याङ्कन  __________"]
            )
    for name, body in [("private-key.json", json.dumps(key)), ("blind.md", "\n\n".join(page))]:
        with (folder / name).open("x", encoding="utf8") as f:
            f.write(body)
