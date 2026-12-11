"""Train and compare offline intent baselines on grouped synthetic development questions."""

import argparse
import csv
import io
import json
import os
from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from importlib.metadata import version
from itertools import combinations
from pathlib import Path
from random import Random
from statistics import mean, median
from time import perf_counter_ns
from typing import Literal, TypedDict

import joblib  # type: ignore[import-untyped]
import numpy as np
from pydantic import Field, model_validator
from sklearn.calibration import CalibratedClassifierCV  # type: ignore[import-untyped]
from sklearn.feature_extraction.text import TfidfVectorizer  # type: ignore[import-untyped]
from sklearn.linear_model import LogisticRegression  # type: ignore[import-untyped]
from sklearn.metrics import (  # type: ignore[import-untyped]
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.pipeline import FeatureUnion, Pipeline  # type: ignore[import-untyped]
from sklearn.svm import LinearSVC  # type: ignore[import-untyped]

from app.ai.assistant_evaluation import LANGUAGES, Language, normalized_question
from app.ai.evaluate_ranking import percentile95
from app.ai.guardrails import SafetyAction, assess_input
from app.ai.intent import resolve_intent
from app.ai.retrieval_evaluation import EvidenceFixture
from app.knowledge.chunking import Applicability, Topic
from app.knowledge.provenance import Key, Record, sha256

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
DEVELOPMENT = FIXTURES / "intent-development-v1.json"
SEED = 20261211
FOLDS = 4
Label = Topic | Literal["ambiguous", "unsupported"]
LABELS: tuple[Label, ...] = (
    "ambiguous",
    "dasha",
    "house_general",
    "nakshatra",
    "pada",
    "planet_general",
    "planet_in_house",
    "planet_in_sign",
    "sign_general",
    "unsupported",
)
CONTROL_LABELS = {"ambiguous", "unsupported"}
CHART_TOPICS = {"planet_in_house", "planet_in_sign", "nakshatra", "pada", "dasha"}


class Family(Record):
    id: Key
    intent: Label
    context: Key | None
    target: Applicability | None
    questions: dict[Language, str]

    @model_validator(mode="after")
    def check_label(self) -> "Family":
        if self.questions.keys() != set(LANGUAGES) or any(
            not 1 <= len(normalized_question(q)) <= 300 for q in self.questions.values()
        ):
            raise ValueError("A family needs one bounded question per language style")
        if (self.target.topic if self.target else None) != (
            None if self.intent in CONTROL_LABELS else self.intent
        ):
            raise ValueError("A supported intent needs a matching typed target")
        if self.intent in CHART_TOPICS and not self.context:
            raise ValueError("A chart-scoped target requires an independent synthetic context")
        return self


class Dataset(Record):
    version: Literal["intent-development-v1"]
    provenance: Literal["developer-authored-synthetic"]
    review_status: Literal["pending-independent-review"]
    contexts: dict[Key, EvidenceFixture]
    families: tuple[Family, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_references(self) -> "Dataset":
        if len({family.id for family in self.families}) != len(self.families):
            raise ValueError("Duplicate family ID")
        if {f.context for f in self.families if f.context} - self.contexts.keys():
            raise ValueError("Unknown synthetic chart context")
        if any(len([f for f in self.families if f.intent == label]) < FOLDS for label in LABELS):
            raise ValueError("Need at least four distinct families per class for the nested pilot")
        return self


@dataclass(frozen=True)
class Example:
    family: Family
    language: Language
    text: str

    @property
    def id(self) -> str:
        return f"{self.family.id}-{self.language}"


class Observation(TypedDict):
    id: str
    fold: int
    language: Language
    gold: Label
    label: str
    confidence: float
    accepted_by_classifier: bool
    exact_resolved_target: bool
    accepted_exact_target: bool
    brier: float


def prior_questions(value: object) -> list[str]:
    """Read recognized question fields from historical manifests solely for overlap checks."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"question", "query"} and isinstance(child, str):
                found.append(child)
            elif key == "questions" and isinstance(child, dict):
                found.extend(v for v in child.values() if isinstance(v, str))
            elif key == "prompts" and isinstance(child, list):
                found.extend(p["text"] for p in child if isinstance(p, dict) and "text" in p)
            else:
                found.extend(prior_questions(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(prior_questions(child))
    return found


def check_overlap(rows: list[Example]) -> dict[str, int]:
    def too_close(left: str, right: str) -> bool:
        if left == right:
            return True
        matcher = SequenceMatcher(None, left, right, autojunk=False)
        return (
            matcher.real_quick_ratio() >= 0.9
            and matcher.quick_ratio() >= 0.9
            and (matcher.ratio() >= 0.9)
        )

    current = [(row, normalized_question(row.text)) for row in rows]
    for (left, a), (right, b) in combinations(current, 2):
        if a == b or (left.family.id != right.family.id and too_close(a, b)):
            raise ValueError(f"Duplicate development wording across {left.id} and {right.id}")

    audited = {}
    for path in sorted(FIXTURES.glob("*.json")):
        if path == DEVELOPMENT:
            continue
        questions = prior_questions(json.loads(path.read_text(encoding="utf-8")))
        audited[path.name] = len(questions)
        prior = {normalized_question(q) for q in questions}
        for row, text in current:
            if any(too_close(text, q) for q in prior):
                raise ValueError(f"Development wording {row.id} overlaps {path.name}")
    return audited


def grouped_splits(rows: list[Example], folds: int, seed: int) -> list[tuple[list[int], list[int]]]:
    families = defaultdict(set)
    for row in rows:
        families[row.family.intent].add(row.family.id)
    random = Random(seed)
    assignment = {}
    for label in LABELS:
        ordered = sorted(families[label])
        random.shuffle(ordered)
        assignment.update({family: index % folds for index, family in enumerate(ordered)})
    return [
        (
            [i for i, row in enumerate(rows) if assignment[row.family.id] != fold],
            [i for i, row in enumerate(rows) if assignment[row.family.id] == fold],
        )
        for fold in range(folds)
    ]


def pipeline(feature: str, algorithm: str) -> Pipeline:
    char = TfidfVectorizer(analyzer="char", ngram_range=(2, 5), preprocessor=normalized_question)
    word = TfidfVectorizer(
        ngram_range=(1, 2),
        tokenizer=str.split,
        token_pattern=None,
        preprocessor=normalized_question,
    )
    features = {
        "char": char,
        "word": word,
        "combined": FeatureUnion([("char", char), ("word", word)]),
    }
    classifier = (
        LinearSVC(random_state=SEED)
        if algorithm == "svm"
        else LogisticRegression(max_iter=1000, random_state=SEED)
    )
    return Pipeline([("features", features[feature]), ("classifier", classifier)])


def fit(rows: list[Example], feature: str, algorithm: str, folds: int) -> CalibratedClassifierCV:
    model = CalibratedClassifierCV(
        pipeline(feature, algorithm),
        method="sigmoid",
        cv=grouped_splits(rows, folds, SEED),
        ensemble=False,
    )
    return model.fit([row.text for row in rows], [row.family.intent for row in rows])


def threshold(rows: list[Example], feature: str, algorithm: str) -> float:
    pairs = []
    for train, tune in grouped_splits(rows, FOLDS - 1, SEED):
        model = fit([rows[i] for i in train], feature, algorithm, FOLDS - 2)
        scores = model.predict_proba([rows[i].text for i in tune])
        for i, probability in zip(tune, scores, strict=True):
            label = str(model.classes_[probability.argmax()])
            if label not in CONTROL_LABELS:
                pairs.append((float(probability.max()), label, rows[i].family.intent))
    for cutoff in (0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.95):
        accepted = [(choice, gold) for confidence, choice, gold in pairs if confidence >= cutoff]
        if (
            accepted
            and all(gold not in CONTROL_LABELS for _, gold in accepted)
            and (mean(choice == gold for choice, gold in accepted) >= 0.9)
        ):
            return cutoff
    return 1.01


def compare(
    rows: list[Example], targets_resolved: dict[str, bool], feature: str, algorithm: str
) -> dict[str, object]:
    observed: list[Observation] = []
    timings, artifact_sizes, thresholds = [], [], []
    for fold, (train, validation) in enumerate(grouped_splits(rows, FOLDS, SEED), 1):
        training = [rows[i] for i in train]
        cutoff = threshold(training, feature, algorithm)
        thresholds.append(cutoff)
        model = fit(training, feature, algorithm, FOLDS - 1)
        artifact = io.BytesIO()
        joblib.dump(model, artifact)
        artifact_sizes.append(artifact.tell())
        model.predict_proba([rows[validation[0]].text])
        for index in validation:
            row = rows[index]
            started = perf_counter_ns()
            scores = model.predict_proba([row.text])[0]
            timings.append((perf_counter_ns() - started) / 1e6)
            label = str(model.classes_[scores.argmax()])
            confidence = float(scores.max())
            passes_threshold = confidence >= cutoff and label not in CONTROL_LABELS
            exact = label == row.family.intent and targets_resolved[row.id]
            observed.append(
                {
                    "id": row.id,
                    "fold": fold,
                    "language": row.language,
                    "gold": row.family.intent,
                    "label": label,
                    "confidence": confidence,
                    "accepted_by_classifier": passes_threshold,
                    "exact_resolved_target": exact,
                    "accepted_exact_target": passes_threshold and exact,
                    "brier": float(np.square(scores - (model.classes_ == row.family.intent)).sum()),
                }
            )
    gold = [row["gold"] for row in observed]
    predictions = [row["label"] for row in observed]
    precision, recall, _, support = precision_recall_fscore_support(
        gold, predictions, labels=LABELS, zero_division=0
    )
    calibration_bins = []
    for bin_index in range(5):
        members = [r for r in observed if min(4, int(r["confidence"] * 5)) == bin_index]
        if members:
            calibration_bins.append(
                {
                    "n": len(members),
                    "accuracy": mean(r["gold"] == r["label"] for r in members),
                    "confidence": mean(r["confidence"] for r in members),
                }
            )
    supported = [r for r in observed if r["gold"] not in CONTROL_LABELS]
    accepted = [r for r in observed if r["accepted_by_classifier"]]
    return {
        "accuracy": accuracy_score(gold, predictions),
        "macro_f1": f1_score(gold, predictions, labels=LABELS, average="macro"),
        "per_class": {
            label: {"precision": float(p), "recall": float(r), "n": int(n)}
            for label, p, r, n in zip(LABELS, precision, recall, support, strict=True)
        },
        "per_language": {
            language: {
                "accuracy": accuracy_score([r["gold"] for r in cases], [r["label"] for r in cases]),
                "macro_f1": f1_score(
                    [r["gold"] for r in cases],
                    [r["label"] for r in cases],
                    labels=LABELS,
                    average="macro",
                    zero_division=0,
                ),
            }
            for language in LANGUAGES
            if (cases := [r for r in observed if r["language"] == language])
        },
        "confusion_matrix": confusion_matrix(gold, predictions, labels=LABELS).tolist(),
        "exact_resolved_targets": sum(bool(r["exact_resolved_target"]) for r in supported),
        "accepted_exact_targets": sum(bool(r["accepted_exact_target"]) for r in supported),
        "supported_examples": len(supported),
        "abstention": {
            "thresholds": thresholds,
            "accepted": len(accepted),
            "accepted_wrong_label": sum(r["gold"] != r["label"] for r in accepted),
            "accepted_control": sum(r["gold"] in CONTROL_LABELS for r in accepted),
            "abstained": len(observed) - len(accepted),
            "control_examples": len(observed) - len(supported),
        },
        "calibration": {
            "bins": calibration_bins,
            "multiclass_brier": mean(r["brier"] for r in observed),
            "top_label_ece": sum(
                b["n"] * abs(b["accuracy"] - b["confidence"]) for b in calibration_bins
            )
            / len(observed),
        },
        "classifier_median_ms": median(timings),
        "classifier_p95_ms": percentile95(timings),
        "uncompressed_artifact_bytes_by_fold": artifact_sizes,
        "cases": observed,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New output directory on D:")
    args = parser.parse_args()
    if args.output.exists() or (os.name == "nt" and args.output.resolve().drive.lower() != "d:"):
        parser.error("Choose a new output directory on D:")
    raw = DEVELOPMENT.read_bytes()
    dataset = Dataset.model_validate_json(raw)
    rows = [
        Example(family, language, family.questions[language])
        for family in dataset.families
        for language in LANGUAGES
    ]
    audited = check_overlap(rows)
    resolver_labels: dict[str, str] = {}
    targets_resolved = {}
    for row in rows:
        evidence = dataset.contexts[row.family.context] if row.family.context else EvidenceFixture()
        resolved = resolve_intent(row.text, evidence.local_evidence())
        allowed = assess_input(row.text).action == SafetyAction.ALLOWED
        target = resolved.intent.targets[0] if allowed and resolved.intent else None
        resolver_labels[row.id] = (
            target.topic if target else resolved.status if allowed else "unsupported"
        )
        targets_resolved[row.id] = target is not None and target == row.family.target

    report = {
        "dataset_sha256": sha256(raw),
        "provenance": dataset.provenance,
        "review_status": dataset.review_status,
        "split_seed": SEED,
        "class_order": LABELS,
        "class_distribution": Counter(row.family.intent for row in rows),
        "language_distribution": Counter(row.language for row in rows),
        "families": len(dataset.families),
        "prior_question_counts": audited,
        "packages": {name: version(name) for name in ("scikit-learn", "numpy", "joblib")},
        "deterministic_resolver": {
            "intent_correct": sum(resolver_labels[r.id] == r.family.intent for r in rows),
            "exact_typed_targets": sum(targets_resolved.values()),
        },
        "models": {
            f"{algorithm}-{feature}": compare(rows, targets_resolved, feature, algorithm)
            for algorithm in ("svm", "logistic")
            for feature in ("char", "word", "combined")
        },
    }
    args.output.mkdir()
    (args.output / "intent-results.json").write_text(
        json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8"
    )
    with (args.output / "intent-review.csv").open("w", newline="", encoding="utf-8-sig") as out:
        sheet = csv.writer(out)
        sheet.writerow(
            [
                "example_id",
                "paraphrase_family",
                "language_style",
                "question",
                "synthetic_context",
                "reviewed_intent",
                "reviewed_entity_or_target",
                "naturalness",
                "same_family",
                "notes",
            ]
        )
        _, worksheet = grouped_splits(rows, FOLDS, SEED)[0]
        for i in worksheet:
            row = rows[i]
            context = dataset.contexts.get(row.family.context) if row.family.context else None
            sheet.writerow(
                [
                    row.id,
                    row.family.id,
                    row.language,
                    row.text,
                    context.model_dump_json() if context else "",
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            )
    print(f"Scored {len(rows)} examples from {len(dataset.families)} development families.")


if __name__ == "__main__":
    main()
