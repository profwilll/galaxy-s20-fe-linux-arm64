# Optional, kept separate from the reproducible kernel and Debian image builds.
FROM r8q-lab:trixie
RUN apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any -o Acquire::Languages=none update \
 && DEBIAN_FRONTEND=noninteractive apt-get --no-install-recommends -y install \
    python3-jsonschema python3-libfdt python3-rfc3987 python3-ruamel.yaml \
 && dpkg-query -W > /opt/r8q-schema.packages \
 && rm -rf /var/lib/apt/lists/*
COPY packages.lock schema-extra.lock /opt/
RUN set -eu; export LC_ALL=C; \
    sort /opt/packages.lock /opt/schema-extra.lock > /tmp/expected; \
    sort /opt/r8q-schema.packages > /tmp/actual; \
    diff -u /tmp/expected /tmp/actual
