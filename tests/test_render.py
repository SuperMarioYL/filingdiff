from __future__ import annotations

import pytest
from typer.testing import CliRunner

from filingdiff.cli import app
from filingdiff.render import render_brief


def test_render_brief_is_not_implemented_in_m1() -> None:
    with pytest.raises(NotImplementedError, match="m3_render_eval"):
        render_brief(None)  # type: ignore[arg-type]


def test_brief_command_fails_loudly_instead_of_printing_an_empty_brief() -> None:
    result = CliRunner().invoke(app, ["brief"])

    assert result.exit_code == 2
    assert "m3_render_eval" in result.output
