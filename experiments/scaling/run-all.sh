#!/usr/bin/env bash
# Runs all scaling experiments, smallest corpus size first:
# every 5000 experiment, then every 10000 experiment, and so on.
# Extra arguments are passed to `forkbench run`, e.g. -s repetitions=1
set -u
cd "$(dirname "$0")/../.."

failed=0
for size in 5000 10000 15000 20000 25000 30000; do
  echo "##### corpus size ${size}"
  # forkbench reports failing experiments at the end and continues with the others
  forkbench run experiments/scaling/*-"${size}".yaml "$@" || failed=1
done
exit "${failed}"
