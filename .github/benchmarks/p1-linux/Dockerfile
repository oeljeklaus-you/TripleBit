ARG BASE
FROM ${BASE}
RUN apt-get update \
    && apt-get install -y --no-install-recommends libstdc++6=14.2.0-19 libgcc-s1=14.2.0-19 libpcre2-8-0=10.46-1~deb13u3 libssl3t64=3.5.10-1~deb13u1 binutils=2.44-3 \
    && rm -rf /var/lib/apt/lists/*
