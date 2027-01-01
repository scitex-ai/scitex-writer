"""A BibTeX entry in the words a person reads."""

import pytest

from scitex_writer._utils._bib_fields import authors, fields_of, plain

ENTRY = r"""@article{basil2020,
  booktitle = "Not the title",
  title = {{Watering of {Basil}} in the {M}orning, at $5$ = five},
  author = {Doe, Jane and M{\"u}ller, Karl},
  year = 2020,
  journal = "Window {"}Sill{"} Letters"
}
"""


@pytest.mark.parametrize(
    "name, value",
    [
        ("title", "{Watering of {Basil}} in the {M}orning, at $5$ = five"),
        ("booktitle", "Not the title"),
        ("author", r"Doe, Jane and M{\"u}ller, Karl"),
        ("year", "2020"),
        ("journal", 'Window {"}Sill{"} Letters'),
    ],
)
def test_a_value_is_read_to_its_own_end(name, value):
    # Arrange
    entry = ENTRY
    # Act
    fields = fields_of(entry)
    # Assert
    assert fields[name] == value


@pytest.mark.parametrize(
    "written, read",
    [
        ("{Watering of {Basil}} in the {M}orning", "Watering of Basil in the Morning"),
        (
            r"{\'E}tude, \v{S}koda, Fran\c{c}ois, na{\"\i}ve",
            "Étude, Škoda, François, naïve",
        ),
        (r"S{\o}ren \& Stra{\ss}e, 5\% of 1--2", "Søren & Straße, 5% of 1–2"),
        (r"The \textit{Ocimum basilicum} plant", "The Ocimum basilicum plant"),
        ("朝の水やり", "朝の水やり"),
    ],
)
def test_braces_and_commands_are_not_shown(written, read):
    # Arrange
    text = written
    # Act
    seen = plain(text)
    # Assert
    assert seen == read


@pytest.mark.parametrize(
    "written, names",
    [
        (r"Doe, Jane and M{\"u}ller, Karl", ["Jane Doe", "Karl Müller"]),
        ("Jane Doe and others", ["Jane Doe", "et al."]),
        ("{The Basil Group, Kyoto}", ["The Basil Group, Kyoto"]),
        ("", []),
    ],
)
def test_authors_are_named_as_people_are(written, names):
    # Arrange
    text = written
    # Act
    seen = authors(text)
    # Assert
    assert seen == names


@pytest.mark.parametrize(
    "broken", ["", "@article{key", "@article{key, title = {open", "@a{k, title ="]
)
def test_an_entry_that_is_not_closed_ends(broken):
    # Arrange
    text = broken
    # Act
    fields = fields_of(text)
    # Assert
    assert set(fields) <= {"title"}


# EOF
