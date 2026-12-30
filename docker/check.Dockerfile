# Reusable dependencies for this repository's local and pull-request checks.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    VIRTUAL_ENV=/opt/venv PATH=/opt/venv/bin:$PATH PRE_COMMIT_HOME=/opt/pre-commit
RUN apt-get update && apt-get install -y --no-install-recommends git make \
    && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv && pip install --no-cache-dir --upgrade pip
COPY pyproject.toml /opt/check/pyproject.toml
RUN python - <<'PY'
from pathlib import Path
import tomllib

config = tomllib.loads(Path("/opt/check/pyproject.toml").read_text())
requirements = (config["build-system"]["requires"] + config["project"]["dependencies"]
                + config["dependency-groups"]["dev"])
Path("/opt/check/requirements.txt").write_text("\n".join(requirements))
PY
RUN pip install --no-cache-dir -r /opt/check/requirements.txt
COPY .pre-commit-config.yaml /opt/check/.pre-commit-config.yaml
RUN git init -q /opt/check \
    && cd /opt/check && pre-commit install-hooks \
    && mkdir /workspace \
    && chown -R 65534:65534 /workspace /opt/pre-commit
ENV HOME=/tmp
USER 65534:65534
WORKDIR /workspace
