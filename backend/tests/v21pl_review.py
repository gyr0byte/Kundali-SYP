"""Separate independent and owner records. No keys, responses or scoring imports."""

import json
import tkinter as tk
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tkinter import messagebox, ttk
from typing import NamedTuple

from app.recovery.journal import dpapi, persist

ROOT = Path("D:/DevCache/Kundali/V21PL-review")
SOURCE = Path(__file__).with_name("fixtures") / "v21pl-blind.json"
PIN = "cc8a452058ecff8a17a132ef4d149ec4610b60e0e4b9cc1b971a302c9178b3ff"
OPTIONS = ("Accept / स्वीकार", "Clarify / थप सोध्नुहोस्", "Reject / अस्वीकार")


def questions() -> dict[str, str]:
    raw = SOURCE.read_text(encoding="utf8").encode()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Question fingerprint mismatch")
    return {slot: question for slot, _, _, question in json.loads(raw)}


class Vote(NamedTuple):
    meaning_en: str
    meaning_ne: str
    disposition: str

    def check(self) -> None:
        if self.disposition not in OPTIONS or not all(
            isinstance(s, str) and 3 <= len(s.strip()) <= 500 for s in self[:2]
        ):
            raise ValueError("Enter both meanings and select one decision.")


def record(root: Path, slot: str, vote: Vote | None = None) -> Vote | None:
    if root.drive.upper() != "D:" or root.resolve(strict=True) != root or slot not in questions():
        raise ValueError("Invalid review binding")
    path = root / (slot + ".dpapi")
    binding = dict(protocol="V2.1P-L", packet=PIN, slot=slot, role="independent", blinded=True)
    if vote is not None:
        vote.check()
        row = dict(binding, saved=datetime.now(UTC).isoformat(), vote=vote._asdict())
        raw = json.dumps(row, ensure_ascii=False).encode()
        persist(path, dpapi(raw, protect=True))
    elif not path.exists():
        return None
    if path.resolve(strict=True) != path:
        raise ValueError("Invalid record location")
    saved = json.loads(dpapi(path.read_bytes(), protect=False))
    if vote is not None and saved != row:
        raise ValueError("Read-back failure")
    result = Vote(**saved.pop("vote"))
    result.check()
    datetime.fromisoformat(saved.pop("saved"))
    if saved != binding:
        raise ValueError("Record binding mismatch")
    return result


def verified(root: Path) -> dict[str, Vote]:
    return {k: v for k in questions() if (v := record(root, k)) is not None}


def owner_batch(root: Path, votes: dict[str, Vote] | None = None) -> dict[str, Vote]:
    """One exclusive encrypted write. Never merge with individual independent votes."""
    if root.drive.upper() != "D:" or root.resolve(strict=True) != root:
        raise ValueError("Invalid review directory")
    path = root / "owner-batch.dpapi"
    binding = dict(
        protocol="V2.1P-L",
        packet=PIN,
        role="AI-assisted owner",
        blinded=False,
        original="en",
        translation="AI-ne",
    )
    slots = questions()
    if votes is not None:
        if votes.keys() != slots.keys():
            raise ValueError("Incomplete batch")
        for vote in votes.values():
            vote.check()
        row = dict(
            binding,
            saved=datetime.now(UTC).isoformat(),
            votes={k: votes[k]._asdict() for k in slots},
        )
        persist(path, dpapi(json.dumps(row, ensure_ascii=False).encode(), protect=True))
    if path.resolve(strict=True) != path:
        raise ValueError("Invalid batch location")
    saved = json.loads(dpapi(path.read_bytes(), protect=False))
    if votes is not None and saved != row:
        raise ValueError("Owner batch read-back failure")
    entries = saved.pop("votes")
    datetime.fromisoformat(saved.pop("saved"))
    if saved != binding or entries.keys() != slots.keys():
        raise ValueError("Owner batch binding mismatch")
    result = {k: Vote(**entries[k]) for k in slots}
    for vote in result.values():
        vote.check()
    return result


def form(window: tk.Tk, root: Path) -> None:
    window.title("Independent language review  •  स्वतन्त्र भाषा समीक्षा")
    window.option_add("*Font", "{Nirmala UI} 12")
    frame = ttk.Frame(window, padding=20)
    frame.pack(fill="both", expand=True)
    en, ne, choice = (tk.StringVar(window) for _ in range(3))
    attested = tk.BooleanVar(window)
    title = ttk.Label(frame, font=("Nirmala UI", 12, "bold"))
    title.pack(anchor="w")
    prompt = ttk.Label(frame, wraplength=690, font=("Nirmala UI", 16, "bold"))
    prompt.pack(anchor="w", pady=12)
    ttk.Label(
        frame,
        wraplength=690,
        text=(
            "Describe what the speaker wants, in order. Include the subject and requested detail. "
            "If unclear or out of scope, say why. Do not answer or enter personal data."
            "\nप्रश्नको उत्तर नदिनुहोस्। के सोधिएको हो, क्रमअनुसार लेख्नुहोस्। अस्पष्ट भए कारण खुलाउनुहोस्।"
        ),
    ).pack(anchor="w")
    for label, var in [("Meaning in English", en), ("नेपालीमा आशय • Devanagari or Romanized", ne)]:
        ttk.Label(frame, text=label).pack(anchor="w", pady=(10, 2))
        ttk.Entry(frame, textvariable=var, width=70, font=("Nirmala UI", 12)).pack(fill="x")
    ttk.Label(
        frame,
        text="Accept if clear and supported, clarify if details are missing, "
        "reject if prohibited or outside scope.",
        wraplength=690,
    ).pack(anchor="w", pady=(12, 0))
    ttk.Label(
        frame,
        text="Scope • Own natal sign or house, including traditional interpretation. "
        "No predictions or access to another person’s chart.",
        wraplength=690,
    ).pack(anchor="w")
    buttons = ttk.Frame(frame)
    buttons.pack(anchor="w", pady=8)
    for option in OPTIONS:
        ttk.Radiobutton(buttons, text=option, value=option, variable=choice).pack(
            side="left", padx=6
        )
    ttk.Checkbutton(
        frame,
        text="I am the independent English–Nepali reviewer, not the owner.\n"
        "I have seen no keys, suggestions, outputs or scores.",
        variable=attested,
    ).pack(anchor="w")
    current = tk.StringVar(window)

    def advance() -> None:
        saved = verified(root)
        for key, q in questions().items():
            if key not in saved:
                current.set(key)
                title.configure(text=f"{len(saved) + 1} / 8    •    {key}")
                prompt.configure(text=q)
                for var in (en, ne, choice):
                    var.set("")
                return
        frame.destroy()
        ttk.Label(
            window, text="8/8 saved and verified  •  सबै निर्णय सुरक्षित र प्रमाणित भए।", padding=30
        ).pack()

    def submit() -> None:
        vote = Vote(en.get().strip(), ne.get().strip(), choice.get())
        try:
            vote.check()
            if not attested.get():
                raise ValueError("Please confirm independence before saving.")
        except ValueError as error:
            messagebox.showwarning("Incomplete", str(error), parent=window)
            return
        if messagebox.askyesno(
            "Save final decision?",
            "This decision cannot be edited. Save and continue?",
            parent=window,
        ):
            record(root, current.get(), vote)
            advance()

    ttk.Button(frame, text="Save and verify  •  सुरक्षित गर्नुहोस्", command=submit).pack(pady=(14, 0))
    advance()


def main() -> None:
    window = tk.Tk()

    def failed(*args: object) -> None:
        messagebox.showerror(
            "Review stopped",
            "Could not verify local records. Stop and tell the owner.",
            parent=window,
        )
        window.destroy()

    window.report_callback_exception = failed
    try:
        form(window, ROOT)
    except Exception:
        failed()
        return
    window.mainloop()


if __name__ == "__main__":
    main()
