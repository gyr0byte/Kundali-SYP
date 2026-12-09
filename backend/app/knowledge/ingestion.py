"""Offline manifest validation and atomic, draft-only imports."""

from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field, field_serializer, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.knowledge import KnowledgeChunk, KnowledgeSource
from app.knowledge.chunking import Chunk
from app.knowledge.provenance import Record, Source, canonical_bytes, sha256


class ManifestConflict(ValueError):
    """An immutable release differs from the previously imported revision."""


class Manifest(Record):
    manifest_schema_version: Literal[1]
    source: Source
    chunks: tuple[Chunk, ...] = Field(min_length=1, max_length=1000)

    @field_validator("manifest_schema_version", mode="before")
    @classmethod
    def integer_schema_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Manifest schema version must be an integer")
        return value

    @field_serializer("chunks")
    def serialize_chunks(self, value: tuple[Chunk, ...]) -> list[Chunk]:
        return sorted(value, key=lambda chunk: chunk.key)

    @model_validator(mode="after")
    def verify_chunks(self) -> "Manifest":
        if len({chunk.key for chunk in self.chunks}) != len(self.chunks):
            raise ValueError("A source release may contain only one revision per logical chunk")
        for chunk in self.chunks:
            if chunk.language != self.source.language:
                raise ValueError("Chunk language must match the source artifact")
            if chunk.content_sha256 != sha256(chunk.text.encode("utf-8")):
                raise ValueError("Chunk checksum mismatch")
        if content_digest(self.chunks) != self.source.content_sha256:
            raise ValueError("Source content checksum mismatch")
        return self


def content_digest(chunks: tuple[Chunk, ...]) -> str:
    entries = [[chunk.key, chunk.text] for chunk in sorted(chunks, key=lambda item: item.key)]
    return sha256(canonical_bytes(entries))


def manifest_digest(manifest: Manifest) -> str:
    """Fingerprint the full release with stable chunk and permitted-use ordering."""
    serialized = manifest.model_dump(mode="json")
    serialized["source"]["rights"]["permitted_uses"].sort()
    return sha256(canonical_bytes(serialized))


def citation_id(source: Source, chunk: Chunk) -> str:
    return f"{source.source_id}@{source.version}/{chunk.key}@{chunk.revision}"


def parse_manifest(payload: bytes, *, artifact: bytes | None = None) -> Manifest:
    if len(payload) > 10_000_000:
        raise ValueError("Manifest is too large")
    # JSON decoders otherwise silently accept duplicate keys.
    import json

    def unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON keys in manifest")
        return result

    manifest = Manifest.model_validate(json.loads(payload, object_pairs_hook=unique_keys))
    if artifact is not None and sha256(artifact) != manifest.source.artifact_sha256:
        raise ValueError("Source artifact checksum mismatch")
    return manifest


@dataclass(frozen=True)
class ImportResult:
    source_id: str
    version: int
    chunk_count: int
    inserted: bool


def import_manifest(
    session: Session, manifest: Manifest, *, allow_test: bool = False
) -> ImportResult:
    """Own one transaction on a fresh session. Never change publication state."""
    source = manifest.source
    if source.collection == "test" and not allow_test:
        raise ValueError("Test manifests require explicit test-mode import")
    digest = manifest_digest(manifest)
    # A racing identical import can win the INSERT. Retry after its commit.
    for attempt in range(2):
        try:
            with session.begin():
                return _insert_release(session, manifest, digest)
        except IntegrityError:
            if attempt:
                raise
    raise AssertionError("Import retry exhausted")


def identical_release_exists(session: Session, manifest: Manifest, digest: str) -> bool:
    """Check stored lineage before importing, or raise on an immutable revision conflict."""
    source = manifest.source
    existing = session.get(KnowledgeSource, (source.source_id, source.version))
    if existing is not None:
        if existing.manifest_sha256 != digest:
            raise ManifestConflict("Release already exists with different immutable content")
        return True
    if source.supersedes_version is None:
        return False
    if session.get(KnowledgeSource, (source.source_id, source.supersedes_version)) is None:
        raise ManifestConflict("Superseded release does not exist")

    previous: dict[str, KnowledgeChunk] = {}
    for previous_chunk in session.scalars(
        select(KnowledgeChunk)
        .where(
            KnowledgeChunk.source_id == source.source_id,
            KnowledgeChunk.source_version < source.version,
        )
        .order_by(KnowledgeChunk.source_version.desc())
    ):
        previous.setdefault(previous_chunk.chunk_key, previous_chunk)
    _verify_revisions(manifest, previous)
    return False


def _verify_revisions(
    manifest: Manifest, previous: dict[str, KnowledgeChunk] | dict[str, Chunk]
) -> None:
    for chunk in manifest.chunks:
        prior = previous.get(chunk.key)
        if prior is None or chunk.revision > prior.revision:
            continue
        if isinstance(prior, Chunk):
            locator = prior.locator.model_dump(mode="json", exclude_none=True)
            applicability = prior.applicability.model_dump(mode="json", exclude_none=True)
        else:
            locator, applicability = prior.locator, prior.applicability
        if (
            chunk.revision < prior.revision
            or chunk.content_sha256 != prior.content_sha256
            or chunk.locator.model_dump(mode="json", exclude_none=True) != locator
            or chunk.applicability.model_dump(mode="json", exclude_none=True) != applicability
        ):
            raise ManifestConflict("Changed chunk requires a new logical revision")


def verify_offline_lineage(manifest: Manifest, ancestors: tuple[tuple[Manifest, str], ...]) -> None:
    """Check a forward manifest against every earlier, independently pinned release."""
    if len(ancestors) + 1 != manifest.source.version:
        raise ManifestConflict("Provide the complete preceding release chain")
    previous: dict[str, Chunk] = {}
    for version, (ancestor, digest) in enumerate(ancestors, 1):
        if (
            ancestor.source.source_id != manifest.source.source_id
            or ancestor.source.version != version
        ):
            raise ManifestConflict("Preceding releases must be ordered and in the same lineage")
        if manifest_digest(ancestor) != digest:
            raise ManifestConflict("Preceding manifest SHA-256 does not match the expected release")
        _verify_revisions(ancestor, previous)
        previous.update((chunk.key, chunk) for chunk in ancestor.chunks)
    _verify_revisions(manifest, previous)


def _insert_release(session: Session, manifest: Manifest, digest: str) -> ImportResult:
    source = manifest.source
    if identical_release_exists(session, manifest, digest):
        return ImportResult(source.source_id, source.version, len(manifest.chunks), False)
    bibliography = source.model_dump(mode="json", exclude={"rights"})
    rights = source.rights.model_dump(mode="json")
    rights["permitted_uses"].sort()
    session.add(
        KnowledgeSource(
            source_id=source.source_id,
            version=source.version,
            supersedes_version=source.supersedes_version,
            tier=source.tier,
            collection=source.collection,
            rights_status=source.rights.status,
            bibliography=bibliography,
            rights=rights,
            artifact_sha256=source.artifact_sha256,
            content_sha256=source.content_sha256,
            manifest_sha256=digest,
        )
    )
    session.flush()
    session.add_all(
        [
            KnowledgeChunk(
                citation_id=citation_id(source, chunk),
                source_id=source.source_id,
                source_version=source.version,
                chunk_key=chunk.key,
                revision=chunk.revision,
                language=chunk.language,
                topic=chunk.applicability.topic,
                tradition=source.tradition,
                locator=chunk.locator.model_dump(mode="json", exclude_none=True),
                applicability=chunk.applicability.model_dump(mode="json", exclude_none=True),
                content=chunk.text,
                content_sha256=chunk.content_sha256,
            )
            for chunk in manifest.chunks
        ]
    )
    return ImportResult(source.source_id, source.version, len(manifest.chunks), True)


if __name__ == "__main__":
    parser = ArgumentParser(description="Dry-run a knowledge manifest without a database")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--artifact", type=Path)
    parser.add_argument(
        "--expected-manifest-sha256",
        help="Require the canonical digest of the intended release",
    )
    parser.add_argument(
        "--prior-release",
        nargs=2,
        action="append",
        metavar=("MANIFEST", "SHA256"),
        help="Check all prior manifests against their known pins, in increasing version order",
    )
    args = parser.parse_args()
    validated = parse_manifest(
        args.manifest.read_bytes(),
        artifact=args.artifact.read_bytes() if args.artifact else None,
    )
    digest = manifest_digest(validated)
    if args.expected_manifest_sha256 is not None and digest != args.expected_manifest_sha256:
        parser.error("Canonical manifest SHA-256 does not match the expected release")
    if args.prior_release is not None:
        try:
            verify_offline_lineage(
                validated,
                tuple(
                    (parse_manifest(Path(path).read_bytes()), pin)
                    for path, pin in args.prior_release
                ),
            )
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print("Pinned preceding release chain verified.")
    print(
        f"Validated {validated.source.source_id}@{validated.source.version}: "
        f"{len(validated.chunks)} chunks. No writes."
    )
    print(f"Canonical manifest SHA-256: {digest}")
