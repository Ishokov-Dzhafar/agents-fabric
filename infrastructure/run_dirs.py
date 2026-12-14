"""The run id pattern and the runs folder, defined once for every reader of a run's files."""
import os
import re
from collections.abc import Mapping

from infrastructure.paths import REPO_ROOT

RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def runs_dir(env: Mapping[str, str] | None = None) -> str:
    """FACTORY_RUNS_DIR as an absolute path, else `<repo>/.runs`."""
    env = os.environ if env is None else env
    return os.path.abspath(env.get("FACTORY_RUNS_DIR") or REPO_ROOT / ".runs")
