# Only the buildenv directory is sent as Docker context.
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
ENV LC_ALL=C.UTF-8 TZ=UTC
COPY debian.sources /etc/apt/sources.list.d/debian.sources
COPY packages.lock /opt/r8q-expected.packages
RUN dpkg --add-architecture arm64 \
 && apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update \
 && DEBIAN_FRONTEND=noninteractive apt-get --no-install-recommends -y install \
    bc bison build-essential busybox-static:arm64 ca-certificates cpio curl \
    debootstrap device-tree-compiler e2fsprogs fakeroot file flex \
    gcc-aarch64-linux-gnu git kmod libelf-dev libc6-dev-arm64-cross libssl-dev \
    openssh-client python3 qemu-system-arm qemu-user rsync shellcheck \
    xz-utils zstd \
 && dpkg-query -W > /opt/r8q-builder.packages \
 && diff -u /opt/r8q-expected.packages /opt/r8q-builder.packages \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /work
