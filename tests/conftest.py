import shutil
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def data_dir(tmp_path):
    """A writable copy of the real data folder that tests can break."""
    target = tmp_path / "data"
    shutil.copytree(DATA, target)
    return target
