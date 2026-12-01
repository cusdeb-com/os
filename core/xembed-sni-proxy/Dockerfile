FROM debian:trixie

ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /workspace

COPY debian/control debian/control
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential fakeroot \
    && apt-get build-dep -y --no-install-recommends . \
    && rm -rf /var/lib/apt/lists/*

ENV LANG=C.UTF-8
