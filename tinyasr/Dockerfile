# Multi-stage build: TinyASR (pinned upstream commit + sse.patch) + Wyoming-wrapper.
# The Swedish/Nordic INT4 model (nl-sv-no-da-is-af) and Silero VAD are baked into the image,
# so the add-on works completely offline once installed.

FROM rust:1.94-slim-bookworm AS build

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src

# TinyASR library source and model weights, fetched at an exact commit hash.
ARG TINYASR_REV=82df8aaa266baacd80f54f80459028dd24e55b31
ARG MODEL=nl-sv-no-da-is-af

RUN git init -q vendor/tinyasr && cd vendor/tinyasr \
    && git remote add origin https://github.com/dkaraush/tinyasr.git \
    && git sparse-checkout set --no-cone /Cargo.toml /README.md "/LICENSE*" "/NOTICE*" /src/ "/models/$MODEL.tzf.gz" /models/silero_vad.onnx.gz \
    && git fetch -q --depth 1 --filter=blob:none origin "$TINYASR_REV" \
    && git checkout -q FETCH_HEAD \
    && mkdir -p /models /licenses \
    && gunzip -c "models/$MODEL.tzf.gz" > /models/model.tzf \
    && gunzip -c models/silero_vad.onnx.gz > /models/silero_vad.onnx \
    && cp LICENSE /licenses/LICENSE-TinyASR \
    && { cp LICENSE-EXCEPTION.md /licenses/LICENSE-EXCEPTION-TinyASR 2>/dev/null || true; } \
    && { cp NOTICE /licenses/NOTICE-TinyASR 2>/dev/null || true; } \
    && rm -rf .git

# Patches to TinyASR itself (SSSE3/SSE2 fallback for older x86-64 CPUs; AVX2 CPUs like Ryzen 5 3500U use AVX2 directly).
COPY patches ./patches
RUN cd vendor/tinyasr && git apply --verbose ../../patches/*.patch

COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN cargo test --release --locked \
    && cargo build --release --locked


FROM debian:bookworm-slim

ARG BUILD_VERSION=1.0.0
ARG BUILD_ARCH=amd64

LABEL \
    io.hass.name="TinyASR SV STT" \
    io.hass.description="Lokal svensk tal-till-text (STT) för Home Assistant Assist via Wyoming" \
    io.hass.type="addon" \
    io.hass.version="${BUILD_VERSION}" \
    io.hass.arch="${BUILD_ARCH}" \
    org.opencontainers.image.title="TinyASR SV STT" \
    org.opencontainers.image.description="Lokal svensk tal-till-text (STT) med TinyASR över Wyoming-protokollet" \
    org.opencontainers.image.source="https://github.com/razzietheman/TinyASR-SV" \
    org.opencontainers.image.licenses="GPL-3.0-or-later"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bash jq curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=build /src/target/release/wyoming-tinyasr /usr/bin/wyoming-tinyasr
COPY --from=build /models/model.tzf /models/model.tzf
COPY --from=build /models/silero_vad.onnx /models/silero_vad.onnx

# License files shipped with the image (GPL-3.0 for add-on & wrapper; TinyASR's own license in LICENSE-TinyASR; Silero VAD MIT in NOTICE.md).
COPY LICENSE /usr/share/licenses/tinyasr-sv/LICENSE
COPY NOTICE.md /usr/share/licenses/tinyasr-sv/NOTICE.md
COPY --from=build /licenses/ /usr/share/licenses/tinyasr-sv/

COPY run.sh /run.sh
RUN chmod 0755 /run.sh /usr/bin/wyoming-tinyasr

EXPOSE 10300
WORKDIR /data

ENTRYPOINT []
CMD ["/run.sh"]
