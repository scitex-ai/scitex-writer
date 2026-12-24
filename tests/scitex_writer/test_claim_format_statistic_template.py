"""Statistic claims typeset by a template (tests the field set does not name).

Pure formatting: no claim store is touched.
"""

from scitex_writer._mcp.handlers._claim_format import _format_statistic, _render_claim

BM = {
    "W": 6.981,
    "p": 5.2e-11,
    "delta": 0.457,
    "template": "$W = {W:.2f}$, $p {p_fmt}$, Cliff's $\\delta = {delta:.2f}$",
}
SMALL_P = {"W": 1.2, "p": 0.042, "template": "W = {W:.1f}, p {p_fmt}"}


def test_shared_template_renders_fields_and_p_fmt():
    # Arrange
    value = BM
    # Act
    rendered = _format_statistic(value, "nature")
    # Assert
    assert rendered == "$W = 6.98$, $p < 0.001$, Cliff's $\\delta = 0.46$"


def test_p_fmt_prints_an_exact_p_in_nature_style():
    # Arrange
    value = SMALL_P
    # Act
    rendered = _format_statistic(value, "nature")
    # Assert
    assert rendered == "W = 1.2, p = 0.042"


def test_p_fmt_drops_the_leading_zero_in_apa_style():
    # Arrange
    value = SMALL_P
    # Act
    rendered = _format_statistic(value, "apa")
    # Assert
    assert rendered == "W = 1.2, p = .042"


def test_per_style_template_wins_over_shared():
    # Arrange
    value = {**BM, "template_plain": "W = {W:.2f}, p {p_fmt}, delta = {delta:.2f}"}
    # Act
    rendered = _format_statistic(value, "plain")
    # Assert
    assert rendered == "W = 6.98, p < 0.001, delta = 0.46"


def test_template_missing_a_field_falls_back_to_the_field_rendering():
    # Arrange
    value = {"t": 4.23, "df": 34, "p": 0.00032, "template": "{nope}"}
    # Act
    rendered = _format_statistic(value, "nature")
    # Assert
    assert rendered == "$t(34) = 4.23$, $p < 0.001$"


def test_without_template_the_field_rendering_is_unchanged():
    # Arrange
    value = {"chi2": 12.345, "df": 1, "p": 0.0004}
    # Act
    rendered = _format_statistic(value, "nature")
    # Assert
    assert rendered == "$\\chi^2(1) = 12.35$, $p < 0.001$"


def test_render_claim_dispatches_statistic_template():
    # Arrange
    claim = {"type": "statistic", "value": BM}
    # Act
    rendered = _render_claim(claim, "nature")
    # Assert
    assert rendered.startswith("$W = 6.98$")
