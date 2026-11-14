import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="m18-tests-")
os.environ["M18_DATABASE_URL"] = f"sqlite:///{Path(_TMP, 'test.db').as_posix()}"   # before config is imported

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
