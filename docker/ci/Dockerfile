FROM golang:1.27 AS lint
ENV GOPROXY=https://proxy.golang.org GOSUMDB=sum.golang.org GOTOOLCHAIN=local GOVCS=*:off GOFLAGS=-buildvcs=false
RUN go install github.com/rhysd/actionlint/cmd/actionlint@v1.7.12

FROM docker:29.8.2-cli AS client

FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
ARG PYTHON_VERSION=3.13.18
ARG NODE_VERSION=24.24.0
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl xz-utils build-essential pkg-config libssl-dev zlib1g-dev \
    libbz2-dev libreadline-dev libsqlite3-dev libffi-dev liblzma-dev libgdbm-dev uuid-dev ffmpeg util-linux \
    && rm -rf /var/lib/apt/lists/*
RUN curl --fail --silent --show-error "https://www.python.org/ftp/python/${PYTHON_VERSION}/Python-${PYTHON_VERSION}.tar.xz" -o /tmp/python.tar.xz \
    && tar -xJf /tmp/python.tar.xz -C /tmp \
    && cd "/tmp/Python-${PYTHON_VERSION}" \
    && ./configure --prefix=/usr/local --with-ensurepip=install \
    && make -j4 && make install \
    && ln -s /usr/local/bin/python3 /usr/local/bin/python \
    && rm -rf /tmp/Python-* /tmp/python.tar.xz
RUN curl --fail --silent --show-error "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-x64.tar.xz" -o /tmp/node.tar.xz \
    && curl --fail --silent --show-error "https://nodejs.org/dist/v${NODE_VERSION}/SHASUMS256.txt" -o /tmp/node-sums.txt \
    && expected="$(awk -v name="node-v${NODE_VERSION}-linux-x64.tar.xz" '$2 == name {print $1}' /tmp/node-sums.txt)" \
    && test -n "$expected" && echo "$expected  /tmp/node.tar.xz" | sha256sum --check \
    && tar -xJf /tmp/node.tar.xz --strip-components=1 -C /usr/local \
    && rm /tmp/node.tar.xz /tmp/node-sums.txt
COPY --from=lint /go/bin/actionlint /usr/local/bin/actionlint
COPY --from=client /usr/local/bin/docker /usr/local/bin/docker
COPY --from=client /usr/local/libexec/docker/cli-plugins/ /usr/local/libexec/docker/cli-plugins/
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright PYTHONDONTWRITEBYTECODE=1 \
    BUILDX_GIT_INFO=false BUILDX_GIT_LABELS=false BUILDX_GIT_CHECK_DIRTY=false
WORKDIR /workspace
