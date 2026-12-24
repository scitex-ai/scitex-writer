"""worth_retrying is true only for the code of tools that gave no answer."""

import pytest

from scitex_writer._dataclasses import CompilationResult


@pytest.mark.parametrize(
    ("code", "expected"), [(75, True), (0, False), (1, False), (77, False), (124, False)]
)
def test_worth_retrying_follows_the_exit_code(code, expected):
    # Arrange
    result = CompilationResult(success=code == 0, exit_code=code, stdout="", stderr="")
    # Act
    retry = result.worth_retrying
    # Assert
    assert retry is expected
