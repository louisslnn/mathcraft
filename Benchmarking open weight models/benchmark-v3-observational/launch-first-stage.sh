#!/bin/bash -l
set -euo pipefail
work="$(cd "$(dirname "$0")" && pwd)"
[[ "$(basename "$work")" == benchmark-v3-observational ]] || { echo 'Extract into $SCRATCH/mathcraft/benchmark-v3-observational' >&2; exit 1; }
module load StdEnv/2023 python/3.11
legacy="${SCRATCH:?}/mathcraft/benchmark-v1"
source "$legacy/bootstrap/bin/activate"
node="${MATHCRAFT_NODE:-node}"
if ! command -v "$node" >/dev/null; then
  echo 'Node.js is required for the frontend renderer. Inspect module avail nodejs, load an available compatible module, and rerun this launcher. No GPU jobs were submitted.' >&2
  exit 1
fi
cd "$work/repo"
# Check the actual rendering dependencies before allocating either GPU job.
MATHCRAFT_NODE="$node" python - <<'PY'
import os
from benchmarks.mathcraft_v3.rendering import Renderer
r=Renderer(os.environ['MATHCRAFT_NODE'])
print('Frontend renderer ready:',r.details,flush=True)
r.close()
PY
python -m benchmarks.mathcraft_v3 submit --work "$work" --stage a-no-thinking --model qwen-9b
python -m benchmarks.mathcraft_v3 submit --work "$work" --stage a-no-thinking --model qwen-27b
