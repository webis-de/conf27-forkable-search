FROM node:18-bookworm

ENV FORKBENCH_IN_DOCKER=1 \
    PIP_BREAK_SYSTEM_PACKAGES=1 \
    PIP_NO_CACHE_DIR=1 \
    FORKBENCH_PAGEFIND=/usr/local/bin/pagefind \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    IR_DATASETS_HOME=/cache/ir_datasets \
    TIRA_CACHE_DIR=/cache/tira \
    HOME=/tmp

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 python3-pip python3-dev build-essential python-is-python3 \
        openjdk-17-jdk-headless wget curl jq git \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g pagefind@^1.1.0

# Heavy Python dependencies first so they stay cached when only forkbench/ changes
RUN python3 -m pip install \
        ir_datasets pytrec_eval playwright click pyyaml \
        spacy tirex-tracker python-terrier pytest lsr-benchmark \
    && python3 -m spacy download en_core_web_sm \
    && python3 -m playwright install --with-deps chromium \
    && chmod -R a+rX /ms-playwright \
    && mkdir -p /cache && chmod 777 /cache

RUN python3 -m pip install pytest-cov matplotlib

# Custom PyTerrier tokenisation jar (for the baseline)
RUN python3 -c "import pyterrier as pt; pt.init(boot_packages=['com.github.terrierteam:terrier-prf:-SNAPSHOT'])" \
    && mkdir -p /root/.pyterrier \
    && wget -q https://files.webis.de/software/pyterrier-plugins/custom-terrier-token-processing-1.0-SNAPSHOT-jar-with-dependencies.jar \
       -O /root/.pyterrier/custom-terrier-token-processing-0.0.1.jar

WORKDIR /opt/forkbench
COPY pyproject.toml ./
COPY forkbench ./forkbench
RUN python3 -m pip install -e .

WORKDIR /work
ENTRYPOINT ["forkbench"]
CMD ["--help"]
