"""Current/prior line alignment (m2_align_diff).

The m1 build only locates and extracts statement rows; alignment into
``LineDelta`` records is a later milestone and intentionally raises here
instead of returning a silently empty or approximate diff.
"""

from __future__ import annotations

from collections.abc import Sequence

from .schema import StatementRow


def build_deltas(rows: Sequence[StatementRow]) -> list[object]:
    """Align current and prior rows per line into LineDelta records."""
    raise NotImplementedError(
        "diff is scheduled for m2_align_diff; this build implements m1 only"
    )
