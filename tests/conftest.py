import shutil
from pathlib import Path

import pytest

# Tests use their own small, stable data set; the shipped data/ can change freely.
DATA = Path(__file__).resolve().parent / "fixtures" / "data"


@pytest.fixture
def data_dir(tmp_path):
    """A writable copy of the real data folder that tests can break."""
    target = tmp_path / "data"
    shutil.copytree(DATA, target)
    return target


def replace(path: Path, old: str, new: str) -> None:
    """Replace the first occurrence of `old` in a data file; fail loudly if it is missing."""
    text = path.read_text()
    assert old in text, f"{old!r} not in {path}"
    path.write_text(text.replace(old, new, 1))
