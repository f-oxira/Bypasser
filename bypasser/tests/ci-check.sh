#!/bin/bash
# Attach a short failure summary to the check without requiring a log download.
set -eu
log=$(mktemp)
trap 'rm -f "$log"' EXIT
set -o pipefail
if "$@" 2>&1 | tee "$log"; then exit 0; fi
python3 - "$log" <<'PY'
import pathlib,re,sys
lines=pathlib.Path(sys.argv[1]).read_text(errors='replace').splitlines()
summary = ' | '.join(line[:180] for line in lines[-12:] if 'https://' not in line)
print('::error::'+re.sub('[^ -~]', '', summary).replace('%','%25'))
PY
exit 1
