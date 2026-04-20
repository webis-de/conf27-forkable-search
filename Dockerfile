# Build Stage
FROM node:18-bullseye AS build-stage

WORKDIR /app

COPY package*.json ./
RUN npm install
RUN npm install stream-json

COPY . .

RUN npm run build

# Runtime Stage
FROM node:18-bullseye AS runtime

# Install system dependencies
RUN apt-get update \
    && apt-get install -y \
        python3 python3-pip python-is-python3 \
        openjdk-11-jdk wget curl jq libffi-dev \
        libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 \
        libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 \
        libxfixes3 libxrandr2 libgbm1 libasound2 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Install Python packages
RUN python3 -m pip install --no-cache-dir \
        jupyter \
        ir_datasets \
        tira \
        python-terrier \
        ijson \
        chatnoir-api \
        playwright \
        pytrec_eval \
        spacy

# Install spaCy language model for english
RUN python3 -m spacy download en_core_web_sm

# Install Playwright browsers
RUN python3 -m playwright install chromium

# Install TIREx tracker CLI 
RUN python3 -m pip install --no-cache-dir tirex-tracker

# Initialize PyTerrier and download custom jar
RUN python3 -c "import pyterrier as pt; pt.init(boot_packages=['com.github.terrierteam:terrier-prf:-SNAPSHOT'])" \
    && mkdir -p /root/.pyterrier \
    && wget https://files.webis.de/software/pyterrier-plugins/custom-terrier-token-processing-1.0-SNAPSHOT-jar-with-dependencies.jar \
       -O /root/.pyterrier/custom-terrier-token-processing-0.0.1.jar

# Copy Node + frontend build
WORKDIR /app
COPY --from=build-stage /app /app

RUN npm install -g serve

# Copy entrypoint script (adjusted for Pagefind + server)
COPY --chmod=755 entrypoint.sh /entrypoint.sh

EXPOSE 3000
ENTRYPOINT ["/entrypoint.sh"]