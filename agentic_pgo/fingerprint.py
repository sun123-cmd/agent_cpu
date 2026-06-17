"""Stable workload fingerprinting helpers."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .types import ToolCall


class WorkloadFingerprinter:
    """Create deterministic fingerprints for repeated agent tool workloads."""

    version = "agentic-pgo-v1"

    @classmethod
    def fingerprint_calls(cls, calls: Iterable[ToolCall]) -> str:
        payload = [call.as_fingerprint_payload() for call in calls]
        return cls.fingerprint_payload({"kind": "tool_calls", "calls": payload})

    @classmethod
    def fingerprint_search(
        cls,
        root: Path | str,
        queries: Sequence[str],
        *,
        case_sensitive: bool = False,
    ) -> str:
        root_path = Path(root).resolve()
        payload = {
            "kind": "workspace_text_search",
            "root_name": root_path.name,
            "queries": list(queries),
            "case_sensitive": case_sensitive,
        }
        return cls.fingerprint_payload(payload)

    @classmethod
    def fingerprint_payload(cls, payload: Mapping[str, Any]) -> str:
        encoded = json.dumps(
            {"version": cls.version, "payload": payload},
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()[:24]
