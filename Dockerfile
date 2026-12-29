ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-alpine AS base

RUN apk update && apk add git \
	# pillow dependencies
	jpeg-dev zlib-dev

FROM base AS python-deps

RUN apk add --virtual build-deps build-base gcc libffi-dev

#Install pdm
RUN pip install -U pip setuptools wheel
RUN pip install pdm

FROM python-deps AS builder

COPY  pyproject.toml pdm.lock README.md /modmail/

WORKDIR /modmail

RUN pdm install --check --prod --no-editable --fail-fast;

ARG INCLUDE_SUPPORTUTILS=false
ARG INCLUDE_PIP=false

RUN if [ "$INCLUDE_SUPPORTUTILS" = "true" ]; then \
        pdm install --prod -G supportutils --no-editable --fail-fast; \
    fi

RUN if [ "$INCLUDE_PIP" = "true" ]; then \
        /modmail/.venv/bin/python -m ensurepip --upgrade; \
    fi

FROM base AS runtime

RUN adduser --disabled-password modmail
USER modmail


ENV USING_DOCKER=yes
COPY --chown=modmail:modmail --from=builder /modmail /modmail

COPY --chown=modmail:modmail . /modmail
WORKDIR /modmail

ENV PATH="/modmail/.venv/bin:${PATH}"

ARG GIT_COMMIT=""
ARG GIT_REF=""
ARG IMAGE_VARIANT="default"
RUN python -c 'import json, os, tomllib; \
    version = tomllib.load(open("pyproject.toml", "rb"))["project"]["version"]; \
    data = { \
        "version": version, \
        "git_commit": os.environ.get("GIT_COMMIT", ""), \
        "git_ref": os.environ.get("GIT_REF", ""), \
        "image_variant": os.environ.get("IMAGE_VARIANT", ""), \
    }; \
    open("build_info.json", "w", encoding="utf-8").write(json.dumps(data, indent=2) + "\n")'

CMD ["python", "bot.py"]

