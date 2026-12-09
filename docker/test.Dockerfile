# Image for the factory's test container. Built only by scripts/build_image.py after the human
# agrees; a test run never builds or pulls. The project's own code is not copied in and the
# project is not installed: only its dependencies (requirements.txt), pytest and mutmut.
# TODO(human): replace PLACEHOLDER_REPLACE_WITH_REAL_DIGEST with the sha256 digest (64 hex
# characters) of python:3.12-slim, e.g. from `docker buildx imagetools inspect python:3.12-slim`.
# The build is refused until then.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt pytest mutmut
WORKDIR /app
