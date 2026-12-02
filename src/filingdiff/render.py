"""Terminal and markdown rendering (m3_render_eval).

Not implemented in the m1 build. The renderer must only ship once every number
it prints can carry a ``file#page=N`` citation.
"""

from __future__ import annotations

from .locate import Extraction


def render_brief(extraction: Extraction) -> str:
    """Render a terminal or markdown brief with page citations."""
    raise NotImplementedError(
        "brief rendering is scheduled for m3_render_eval; this build implements m1 only"
    )
