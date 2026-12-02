from __future__ import annotations

import pytest
from typer.testing import CliRunner

from filingdiff.cli import app
from filingdiff.diff import build_deltas


def test_build_deltas_is_not_implemented_in_m1() -> None:
    with pytest.raises(NotImplementedError, match="m2_align_diff"):
        build_deltas([])


def test_diff_command_fails_loudly_instead_of_printing_an_empty_diff() -> None:
    result = CliRunner().invoke(app, ["diff"])

    assert result.exit_code == 2
    assert "m2_align_diff" in result.output
