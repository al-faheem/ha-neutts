# The speech engine, built from a pinned commit of github.com/neuphonic/neutts (version 2.0.1).
FROM debian:bookworm-slim AS engine
ARG NEUTTS_COMMIT=508ae30ef672c0c523365d1671fbbd29851ada4d
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates curl cmake make g++ python3 xz-utils
WORKDIR /build
RUN git init -q . \
 && git remote add origin https://github.com/neuphonic/neutts.git \
 && git fetch -q --depth 1 origin "$NEUTTS_COMMIT" \
 && git checkout -q FETCH_HEAD
# TELEMETRY_DEFAULT=-1 and the empty URL compile the engine's usage reports out.
RUN cmake -S runtime -B out -DCMAKE_BUILD_TYPE=Release -DNEUTTS_SHARED=ON -DNEUTTS_CLI=OFF \
      -DNEUTTS_TELEMETRY_DEFAULT=-1 -DNEUTTS_TELEMETRY_URL= \
 && cmake --build out -j"$(nproc)" --target neutts \
 && strip --strip-unneeded out/libneutts.so \
 && mkdir -p /engine/lib /engine/licenses \
 && cp -r out/libneutts.so out/neutts-data /engine/lib/ \
 && cp -r neutts/voices /engine/voices \
 && cp -r LICENSE runtime/THIRD_PARTY_NOTICES.md runtime/licenses /engine/licenses/

FROM ghcr.io/home-assistant/amd64-base-debian:bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates libstdc++6 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN python3 -m venv /app/venv
ENV PATH="/app/venv/bin:$PATH"
RUN pip3 install --no-cache-dir wyoming==1.8.0 "numpy<2.3"

COPY --from=engine /engine/ ./
COPY src/ .
COPY rootfs/ /
RUN chmod a+x /etc/s6-overlay/s6-rc.d/*/run

ARG BUILD_VERSION
ARG BUILD_ARCH
LABEL io.hass.version=${BUILD_VERSION} io.hass.arch="${BUILD_ARCH}" io.hass.type="addon"

EXPOSE 10221
ENTRYPOINT ["/init"]
