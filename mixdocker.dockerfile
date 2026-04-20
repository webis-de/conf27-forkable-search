# Build stage
FROM node:16 as build-stage

WORKDIR /app

COPY package*.json ./
RUN npm install

COPY . .

RUN npm run build

# Scriptor stage
FROM node:16 as scriptor-stage

# Install necessary dependencies
RUN apt-get update && apt-get install -y \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install Scriptor globally
RUN npm install -g @webis-de/scriptor

# Clone the Scriptor repository (if needed for additional resources)
RUN git clone https://github.com/webis-de/scriptor.git /scriptor

# Set up your script directory
COPY scripts /scripts

# Production stage
FROM joseluisq/static-web-server:2

COPY --from=build-stage /app/dist /public

EXPOSE 3000

CMD ["--port", "3000", "--root", "/public"]

# Execute Scriptor
FROM scriptor-stage as execute-scriptor

COPY --from=build-stage /app/dist /public

WORKDIR /script

CMD ["scriptor", "--script-directory", "/scripts", "--input", "{\"url\":\"http://localhost:3000\"}", "--output-directory", "/output"]
