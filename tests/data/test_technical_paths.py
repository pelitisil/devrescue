import pytest

from devrescue.data.technical_paths import parse_source_path


def test_plain_path_is_preserved():
    path = "src/main/java/rx/Example.java"

    result = parse_source_path(path)

    assert result.raw_path == path
    assert result.current_path == path
    assert result.previous_path is None


def test_braced_rename():
    path = "src/{main => test}/java/rx/Example.java"

    result = parse_source_path(path)

    assert result.raw_path == path
    assert result.previous_path == "src/main/java/rx/Example.java"
    assert result.current_path == "src/test/java/rx/Example.java"


def test_plain_rename():
    path = "operators.html => operators.md"

    result = parse_source_path(path)

    assert result.raw_path == path
    assert result.previous_path == "operators.html"
    assert result.current_path == "operators.md"


@pytest.mark.parametrize(
    ("path", "previous", "current"),
    [
        ("src/{ => internal/}Example.java",
         "src/Example.java", "src/internal/Example.java"),
        ("src/{internal/ => }Example.java",
         "src/internal/Example.java", "src/Example.java"),
    ],
)
def test_rename_with_empty_segment(path, previous, current):
    result = parse_source_path(path)

    assert result.raw_path == path
    assert result.previous_path == previous
    assert result.current_path == current


@pytest.mark.parametrize(
    "path",
    [
        None,
        "",
        "   ",
        "old=>new",
        "old => ",
        " => new",
        "same => same",
        "a => b => c",
        "src/{old => new/File.java",
        "src/old => new}/File.java",
    ],
)
def test_invalid_input_is_rejected(path):
    with pytest.raises(ValueError):
        parse_source_path(path)
