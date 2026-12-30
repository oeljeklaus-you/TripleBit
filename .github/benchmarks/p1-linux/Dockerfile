ARG BASE
FROM ${BASE}
RUN apt-get update \
    && apt-get install -y --no-install-recommends libstdc++6 libgcc-s1 libpcre2-8-0 libssl3t64 binutils \
    && rm -rf /var/lib/apt/lists/*
