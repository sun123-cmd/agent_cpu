"""A demonstrable optimizer for repeated workspace text search."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence

from .artifacts import ArtifactMetadata, ArtifactStore
from .fingerprint import WorkloadFingerprinter
from .guard import Guard, Rollback
from .planner import OptimizationPlan, Planner, ProfileBuilder
from .proxy import ToolProxy

NGRAM_SIZE = 3
DEFAULT_TEXT_SUFFIXES = {
    ".cfg",
    ".csv",
    ".ini",
    ".json",
    ".log",
    ".md",
    ".py",
    ".rst",
    ".text",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}


def _iter_text_files(
    root: Path | str,
    *,
    suffixes: Optional[Iterable[str]] = None,
) -> Iterable[Path]:
    root_path = Path(root)
    allowed = set(suffixes or DEFAULT_TEXT_SUFFIXES)
    for path in sorted(root_path.rglob("*")):
        if not path.is_file():
            continue
        if any(part.startswith(".") for part in path.relative_to(root_path).parts):
            continue
        if path.suffix.lower() not in allowed:
            continue
        yield path


def _searchable(text: str, *, case_sensitive: bool) -> str:
    return text if case_sensitive else text.lower()


def baseline_text_search(
    root: Path | str,
    query: str,
    *,
    case_sensitive: bool = False,
    suffixes: Optional[Iterable[str]] = None,
) -> List[Dict[str, object]]:
    """Scan every text file and return line matches for query."""

    root_path = Path(root)
    needle = _searchable(query, case_sensitive=case_sensitive)
    results: List[Dict[str, object]] = []
    for path in _iter_text_files(root_path, suffixes=suffixes):
        try:
            with path.open("r", encoding="utf-8") as handle:
                for line_number, line in enumerate(handle, start=1):
                    haystack = _searchable(line, case_sensitive=case_sensitive)
                    if needle in haystack:
                        results.append(
                            {
                                "path": path.relative_to(root_path).as_posix(),
                                "line": line_number,
                                "text": line.rstrip("\n"),
                            }
                        )
        except UnicodeDecodeError:
            continue
    return results


@dataclass
class InvertedIndex:
    """In-memory inverted index loaded from an artifact."""

    root: str
    case_sensitive: bool
    lines: List[Dict[str, object]]
    postings: Dict[str, List[int]]
    file_count: int
    line_count: int
    ngram_size: int = NGRAM_SIZE
    workspace_digest: str = ""
    skipped_files: int = 0

    @classmethod
    def from_payload(cls, payload: Mapping[str, object]) -> "InvertedIndex":
        postings = payload.get("postings", {})
        if not isinstance(postings, dict):
            postings = {}
        lines = payload.get("lines", [])
        if not isinstance(lines, list):
            lines = []
        return cls(
            root=str(payload.get("root", "")),
            case_sensitive=bool(payload.get("case_sensitive", False)),
            lines=[dict(item) for item in lines],  # type: ignore[arg-type]
            postings={
                str(key): [int(item) for item in value]  # type: ignore[union-attr]
                for key, value in postings.items()
            },
            file_count=int(payload.get("file_count", 0)),
            line_count=int(payload.get("line_count", 0)),
            ngram_size=int(payload.get("ngram_size", NGRAM_SIZE)),
            workspace_digest=str(payload.get("workspace_digest", "")),
            skipped_files=int(payload.get("skipped_files", 0)),
        )

    def search(self, query: str) -> List[Dict[str, object]]:
        normalized = query if self.case_sensitive else query.lower()
        candidate_ids = self._candidate_line_ids(normalized)
        results = []
        for line_id in candidate_ids:
            if 0 <= line_id < len(self.lines):
                entry = self.lines[line_id]
                haystack = _searchable(
                    str(entry.get("text", "")),
                    case_sensitive=self.case_sensitive,
                )
                if normalized in haystack:
                    results.append(dict(entry))
        return results

    def _candidate_line_ids(self, normalized_query: str) -> Sequence[int]:
        if normalized_query == "" or len(normalized_query) < self.ngram_size:
            return range(len(self.lines))
        query_grams = _ngrams(normalized_query, self.ngram_size)
        if not query_grams:
            return range(len(self.lines))
        postings = [self.postings.get(gram, []) for gram in query_grams]
        if any(not line_ids for line_ids in postings):
            return []
        candidate_ids = set(postings[0])
        for line_ids in postings[1:]:
            candidate_ids.intersection_update(line_ids)
            if not candidate_ids:
                return []
        return sorted(candidate_ids)


def _ngrams(text: str, size: int = NGRAM_SIZE) -> List[str]:
    if len(text) < size:
        return []
    return list({text[index : index + size] for index in range(len(text) - size + 1)})


def _update_digest(
    digest: "hashlib._Hash",
    rel_path: str,
    line_number: int,
    text: str,
) -> None:
    digest.update(rel_path.encode("utf-8"))
    digest.update(b"\0")
    digest.update(str(line_number).encode("ascii"))
    digest.update(b"\0")
    digest.update(text.encode("utf-8"))
    digest.update(b"\n")


def build_inverted_index_artifact(
    root: Path | str,
    store: ArtifactStore,
    *,
    case_sensitive: bool = False,
    suffixes: Optional[Iterable[str]] = None,
) -> ArtifactMetadata:
    """Build and persist a substring-preserving n-gram index for a workspace."""

    root_path = Path(root).resolve()
    lines: List[Dict[str, object]] = []
    postings: Dict[str, List[int]] = {}
    file_count = 0
    line_count = 0
    skipped_files = 0
    workspace_digest = hashlib.sha256()
    for path in _iter_text_files(root_path, suffixes=suffixes):
        rel_path = path.relative_to(root_path).as_posix()
        try:
            text_body = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            skipped_files += 1
            workspace_digest.update(f"skipped:{rel_path}\n".encode("utf-8"))
            continue
        file_count += 1
        for line_number, line in enumerate(
            text_body.splitlines(keepends=True),
            start=1,
        ):
            line_count += 1
            text = line.rstrip("\n")
            _update_digest(workspace_digest, rel_path, line_number, text)
            entry = {
                "path": rel_path,
                "line": line_number,
                "text": text,
            }
            line_id = len(lines)
            lines.append(entry)
            searchable = _searchable(text, case_sensitive=case_sensitive)
            for gram in _ngrams(searchable, NGRAM_SIZE):
                postings.setdefault(gram, []).append(line_id)
    digest_hex = workspace_digest.hexdigest()
    payload = {
        "root": str(root_path),
        "case_sensitive": case_sensitive,
        "index_kind": "substring_ngram",
        "ngram_size": NGRAM_SIZE,
        "workspace_digest": digest_hex,
        "lines": lines,
        "postings": postings,
        "file_count": file_count,
        "line_count": line_count,
        "skipped_files": skipped_files,
    }
    artifact_key = "inverted_index-" + WorkloadFingerprinter.fingerprint_payload(
        {
            "root": str(root_path),
            "case_sensitive": case_sensitive,
            "index_kind": "substring_ngram",
            "workspace_digest": digest_hex,
        }
    )
    return store.put_json("inverted_index", payload, key=artifact_key)


def load_inverted_index(store: ArtifactStore, artifact_id: str) -> InvertedIndex:
    body = store.read_json(artifact_id)
    return InvertedIndex.from_payload(body.get("payload", {}))


class TextSearchOptimizer:
    """Plan/build/review optimizer for repeated text search calls."""

    def __init__(
        self,
        root: Path | str,
        store: ArtifactStore,
        *,
        case_sensitive: bool = False,
        planner: Optional[Planner] = None,
    ) -> None:
        self.root = Path(root)
        self.store = store
        self.case_sensitive = case_sensitive
        self.planner = planner or Planner()
        self.profile = ProfileBuilder()
        self.guard = Guard()
        self.rollback = Rollback(store)
        self.artifact: Optional[ArtifactMetadata] = None
        self.index: Optional[InvertedIndex] = None
        self.baseline_proxy = ToolProxy(
            "workspace_text_search",
            lambda query: baseline_text_search(
                self.root,
                query,
                case_sensitive=self.case_sensitive,
            ),
            metadata={"root": self.root.name, "case_sensitive": self.case_sensitive},
        )
        self.optimized_proxy = ToolProxy(
            "workspace_text_search",
            self._optimized_search_impl,
            metadata={"root": self.root.name, "case_sensitive": self.case_sensitive},
        )

    def observe_baseline(self, queries: Sequence[str]) -> List[List[Dict[str, object]]]:
        observed = []
        first_new_call = len(self.baseline_proxy.calls)
        for query in queries:
            observed.append(self.baseline_proxy(query))
        self.profile.extend(self.baseline_proxy.calls[first_new_call:])
        return observed

    def plan(self) -> OptimizationPlan:
        return self.planner.plan(self.profile.summarize())

    def build(self, plan: OptimizationPlan) -> Optional[ArtifactMetadata]:
        if not plan.should_build or plan.strategy != "build_inverted_index":
            return None
        self.artifact = build_inverted_index_artifact(
            self.root,
            self.store,
            case_sensitive=self.case_sensitive,
        )
        self.index = load_inverted_index(self.store, self.artifact.artifact_id)
        return self.artifact

    def optimized_search(self, query: str) -> List[Dict[str, object]]:
        return self.optimized_proxy(
            query,
            optimized=self.index is not None,
            artifact_id=self.artifact.artifact_id if self.artifact else None,
        )

    def _optimized_search_impl(self, query: str) -> List[Dict[str, object]]:
        if self.index is None:
            return baseline_text_search(
                self.root,
                query,
                case_sensitive=self.case_sensitive,
            )
        return self.index.search(query)

    def review_correctness(self, queries: Sequence[str]) -> bool:
        if self.artifact is None:
            return False
        for query in queries:
            baseline = baseline_text_search(
                self.root,
                query,
                case_sensitive=self.case_sensitive,
            )
            optimized = self.optimized_search(query)
            if not self.guard.compare_search_results(baseline, optimized):
                self.rollback.rollback_artifact(
                    self.artifact.artifact_id,
                    reason=f"Correctness failed for query {query!r}",
                )
                self.artifact = None
                self.index = None
                return False
        return True
