FROM python:3.11-slim

# perf opcional para el backend nativo; py-spy vía pip
RUN apt-get update \
    && apt-get install -y --no-install-recommends procps \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY pepe_profiler ./pepe_profiler
RUN pip install --no-cache-dir ".[mysql]" py-spy

VOLUME ["/app/profiles"]
ENTRYPOINT ["pepe-profiler"]
CMD ["--help"]
