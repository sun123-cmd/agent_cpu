"""File-backed artifact store for optimization outputs."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping


@dataclass(frozen=True)
class ArtifactMetadata:
    artifact_id: str
    kind: str
    path: Path
    created_at: float
    size_bytes: int


class ArtifactStore:
    """A small JSON artifact store.

    The store is intentionally simple: artifacts are immutable JSON files named
    by kind and content hash. Benchmarks pass a temporary directory so the
    repository is not polluted at runtime.
    """

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put_json(
        self,
        kind: str,
        payload: Mapping[str, Any],
        *,
        key: str | None = None,
    ) -> ArtifactMetadata:
        body = {
            "kind": kind,
            "payload": payload,
            "created_at": time.time(),
        }
        encoded_payload = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
        digest = hashlib.sha256(encoded_payload).hexdigest()[:24]
        artifact_id = key or f"{kind}-{digest}"
        path = self.path_for(artifact_id)
        path.write_text(json.dumps(body, sort_keys=True), encoding="utf-8")
        return ArtifactMetadata(
            artifact_id=artifact_id,
            kind=kind,
            path=path,
            created_at=body["created_at"],
            size_bytes=path.stat().st_size,
        )

    def read_json(self, artifact_id: str) -> Dict[str, Any]:
        path = self.path_for(artifact_id)
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def path_for(self, artifact_id: str) -> Path:
        return self.root / f"{artifact_id}.json"

    def exists(self, artifact_id: str) -> bool:
        return self.path_for(artifact_id).exists()

    def delete(self, artifact_id: str) -> None:
        path = self.path_for(artifact_id)
        if path.exists():
            path.unlink()
