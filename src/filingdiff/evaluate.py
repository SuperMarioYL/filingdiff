"""Manifest-driven evaluation (m3_render_eval).

Not implemented in the m1 build.
"""

from __future__ import annotations

from pathlib import Path


def run_eval(pdf_dir: Path, manifest_path: Path) -> dict[str, object]:
    """Report row error rate, unresolved ratio, and per-filing duration."""
    raise NotImplementedError(
        "eval is scheduled for m3_render_eval; this build implements m1 only"
    )
