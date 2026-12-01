import shutil
from pathlib import Path

import pytest

# Tests use their own small, stable data set; the shipped data/ can change freely.
DATA = Path(__file__).resolve().parent / "fixtures" / "data"
SHIPPED_DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def data_dir(tmp_path):
    """A writable copy of the real data folder that tests can break."""
    target = tmp_path / "data"
    shutil.copytree(DATA, target)
    return target


# Edits the sling's usable_by to a tag no creature has (used by warning tests).
SLING_UNKNOWN_TAG = ('sling,Sling,slings,weapon,simple_ranged,standard,0.1,0,false,true,humanoid;armed,', 'sling,Sling,slings,weapon,simple_ranged,standard,0.1,0,false,true,humanoid;giant,')


def replace(path: Path, old: str, new: str) -> None:
    """Replace the first occurrence of `old` in a data file; fail loudly if it is missing."""
    text = path.read_text()
    assert old in text, f"{old!r} not in {path}"
    path.write_text(text.replace(old, new, 1))
