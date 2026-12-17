#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
gcc -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie tests/stability.c -o "$work/check"
cd "$work"
if [[ -z ${STABILITY_RUNS:-} ]]; then
    timeout 120 ./check
    exit 0
fi
first=${STABILITY_SEED:-1}
if ! [[ $first =~ ^[0-9]{1,9}$ && $STABILITY_RUNS =~ ^[1-9][0-9]{0,2}$ ]]; then
    echo 'Use a decimal starting seed (0 to 999999999) and 1 to 999 runs.' >&2
    exit 2
fi
for ((i=0; i<STABILITY_RUNS; i++)); do
    mkdir "$i"
    (cd "$i"; STABILITY_SEED=$((10#$first+i)) timeout 120 ../check)
done
echo "$((21000*STABILITY_RUNS)) transitions across $STABILITY_RUNS independent seeds passed."
