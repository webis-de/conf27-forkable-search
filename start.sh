#!/bin/sh

# Start the static web server in the background
static-web-server --port 3000 --root /public &

# Run Scriptor
scriptor --script-directory /script --input '{"url":"http://localhost:3000"}' --output-directory /output
