"""Encode the pinned offline retrieval manifest with a verified local E5 snapshot."""

import argparse
import ctypes
import json
import os
from ctypes import wintypes
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter

from app.ai.embeddings import EmbeddingConfig
from app.ai.evaluate_hybrid import FIXTURE_DIGEST, LOCAL_E5, VectorArchive, pinned_bytes
from app.ai.evaluate_ranking import percentile95
from app.knowledge.provenance import Digest, Record, canonical_bytes, sha256

TOKEN_LIMIT = 512


class Document(Record):
    text: str
    content_sha256: Digest
    language: str


class Manifest(Record):
    config: EmbeddingConfig
    fixture_sha256: Digest
    documents: dict[str, Document]
    queries: dict[Digest, str]

    def encoder_inputs(self) -> tuple[list[str], list[str]]:
        if self.config != LOCAL_E5 or self.fixture_sha256 != FIXTURE_DIGEST:
            raise ValueError("Expected the pinned E5 retrieval manifest")
        if not self.documents or not self.queries:
            raise ValueError("The E5 evaluation requires documents and queries")
        for document in self.documents.values():
            if sha256(document.text.encode()) != document.content_sha256:
                raise ValueError("Manifest document content digest mismatch")
        for digest, query in self.queries.items():
            if not query.startswith("query: ") or sha256(query.encode()) != digest:
                raise ValueError("Manifest query prefix or content digest mismatch")
        return [f"passage: {doc.text}" for doc in self.documents.values()], list(
            self.queries.values()
        )


def peak_memory() -> dict[str, int]:
    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    handle = ctypes.windll.kernel32.GetCurrentProcess
    handle.restype = wintypes.HANDLE
    read = ctypes.windll.psapi.GetProcessMemoryInfo
    read.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    if not read(handle(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError()
    return {
        "peak_working_set_bytes": counters.PeakWorkingSetSize,
        "peak_commit_bytes": counters.PeakPagefileUsage,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument(
        "--model", type=Path, required=True, help="Checksum-verified snapshot on D:"
    )
    parser.add_argument("--output", type=Path, required=True, help="New output directory on D:")
    args = parser.parse_args()
    model_path = args.model.resolve(strict=True)
    if (
        os.name != "nt"
        or model_path.drive.lower() != "d:"
        or args.output.resolve().drive.lower() != "d:"
        or not (model_path / "model.safetensors").is_file()
    ):
        parser.error("This experiment needs a verified D: model and a new D: output on Windows")
    if args.output.exists():
        parser.error("The output directory already exists")
    manifest = Manifest.model_validate_json(pinned_bytes(args.manifest, args.manifest_sha256))
    passages, queries = manifest.encoder_inputs()

    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    started = perf_counter()
    import torch
    from sentence_transformers import SentenceTransformer

    import_ms = (perf_counter() - started) * 1000
    torch.set_num_threads(2)
    started = perf_counter()
    model = SentenceTransformer(
        str(model_path),
        device="cpu",
        local_files_only=True,
        trust_remote_code=False,
        model_kwargs={"use_safetensors": True},
    )
    load_ms = (perf_counter() - started) * 1000
    if model.max_seq_length != TOKEN_LIMIT:
        raise ValueError("Unexpected pinned E5 token limit")

    started = perf_counter()
    token_lengths = [
        len(model.tokenizer(text, add_special_tokens=True, truncation=False)["input_ids"])
        for text in (*passages, *queries)
    ]
    if max(token_lengths) > TOKEN_LIMIT:
        raise ValueError("At least one prefixed input would be truncated")
    token_check_ms = (perf_counter() - started) * 1000

    started = perf_counter()
    documents = model.encode(passages, batch_size=2, normalize_embeddings=True)
    documents_ms = (perf_counter() - started) * 1000
    query_vectors = []
    query_ms = []
    for query in queries:
        started = perf_counter()
        query_vectors.append(model.encode(query, normalize_embeddings=True))
        query_ms.append((perf_counter() - started) * 1000)
    for vector in (*documents, *query_vectors):
        if len(vector) != 384 or not abs(float(vector @ vector) - 1.0) < 1e-5:
            raise ValueError("Expected a finite, unit-normalized 384-dimensional output")
    archive = VectorArchive(
        manifest_sha256=args.manifest_sha256,
        config=LOCAL_E5,
        documents=dict(
            zip(manifest.documents, (tuple(v.tolist()) for v in documents), strict=True)
        ),
        queries=dict(
            zip(manifest.queries, (tuple(v.tolist()) for v in query_vectors), strict=True)
        ),
    )
    raw_archive = canonical_bytes(archive.model_dump(mode="json"))
    metrics = {
        "archive_sha256": sha256(raw_archive),
        "model_disk_bytes": sum(p.stat().st_size for p in model_path.rglob("*") if p.is_file()),
        "packages": {
            name: version(name) for name in ("torch", "transformers", "sentence-transformers")
        },
        "imports_ms": import_ms,
        "cold_process_model_load_ms": load_ms,
        "token_check_ms": token_check_ms,
        "max_tokens_including_prefix_and_special_tokens": max(token_lengths),
        "truncated_inputs": 0,
        "documents": len(passages),
        "queries": len(queries),
        "document_encoding_ms": documents_ms,
        "warm_single_query_median_ms": median(query_ms),
        "warm_single_query_p95_ms": percentile95(query_ms),
        **peak_memory(),
    }
    args.output.mkdir()
    (args.output / "vectors.json").write_bytes(raw_archive)
    (args.output / "encoding.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
