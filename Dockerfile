# Keep the full and slim Docker Official Python images on the same Debian release.
FROM docker.io/library/python:3.13-trixie@sha256:80f8a540be36b8fb1251fea043e42ce01539c45232e5d7b032d79f9b0dcb3efc AS build
ARG BUILD_JOBS=2
ARG SOURCE_DATE_EPOCH=315532800
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY packaging/container/build-tools.txt /tmp/build-tools.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --no-deps --require-hashes -r /tmp/build-tools.txt
COPY Makefile VERSION LICENSE NOTICE ./
COPY include ./include
COPY src ./src
COPY python ./python
COPY packaging/container/build-wheel.sh /tmp/build-wheel.sh
RUN --network=none make -j "$BUILD_JOBS" BUILD=/tmp/native all \
    && install -D -m 0755 /tmp/native/triplebit /out/bin/triplebit \
    && sh /tmp/build-wheel.sh

FROM docker.io/library/python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/var/lib/triplebit TMPDIR=/tmp
COPY --from=build /out/bin/triplebit /usr/local/bin/triplebit
COPY --chmod=0644 --from=build /src/LICENSE /src/NOTICE /usr/local/share/triplebit/
COPY --chmod=0644 --from=build /src/src/rdf/UNICODE-LICENSE.txt /usr/local/share/triplebit/licenses/UNICODE-LICENSE.txt
RUN --network=none --mount=type=bind,from=build,source=/out/wheels,target=/wheelhouse \
    python -m pip install --no-cache-dir --no-compile --no-index --no-deps /wheelhouse/*.whl \
    && install -d -m 0700 -o 10001 -g 10001 /var/lib/triplebit /backup \
    && install -m 0400 -o 10001 -g 10001 /dev/null /var/lib/triplebit/.triplebit-volume \
    && install -m 0400 -o 10001 -g 10001 /dev/null /backup/.triplebit-volume
WORKDIR /var/lib/triplebit
USER 10001:10001
# The service itself binds to loopback. No port is published or declared.
CMD ["triplebit-serve", "/var/lib/triplebit/live", "--dataset"]
