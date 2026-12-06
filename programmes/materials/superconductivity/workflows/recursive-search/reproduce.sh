#!/usr/bin/env bash
# SPDX-License-Identifier: MPL-2.0
# Run from the RC3 checkout with the material-science and sibling environments set up.
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
cd "$repo"
workflow="$repo/programmes/materials/superconductivity/workflows/recursive-search"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONPATH="$repo/src"
: "${EL_SC44_OPERATOR_PROFILE:?Select an authorized EL operator profile}"
mode=${1:-verify}
rc3() { uv run --no-sync python "$workflow/$1" "${@:2}"; }
if [[ $mode == verify ]]; then
    rc3 readout/closeout.py
    exit 0
fi
if [[ $mode != replay ]]; then echo "Choose verify or replay." >&2; exit 2; fi
: "${EL_SC44_RUN:?Choose a fresh run name}"
: "${EL_SC44_HISTORICAL_SOURCE:?Select the authorized historical materials Git repository}"
: "${EL_SC44_HISTORICAL_PYTHON:?Select its locked Python 3.11 executable}"
sibling() { "$EL_SC44_HISTORICAL_PYTHON" "$workflow/$1" "${@:2}"; }
run=$(rc3 selected_inputs.py run)
portfolio=$(rc3 selected_inputs.py portfolio)
rc3 selected_inputs.py verify-portfolio
for part in nims bee bee-ids cerqueira; do rc3 sources.py "$part"; done
uv pip install --python "$EL_SC44_HISTORICAL_PYTHON" --target "$run/runtime/bo-site" --no-deps --index-url https://pypi.org/simple \
  'torch @ https://download-r2.pytorch.org/whl/cpu/torch-2.13.0%2Bcpu-cp311-cp311-manylinux_2_28_x86_64.whl#sha256=6746dbcbeb526eb61330b76b41ff1b4eb848951103a892eeb080dfa2b264667b' \
  botorch==0.18.1 gpytorch==1.15.2 linear-operator==0.6.1 multipledispatch==1.0.0 ninja==1.13.0 pyre-extensions==0.0.32 \
  typing-inspect==0.9.0 filelock==3.32.3 jinja2==3.1.6 markupsafe==3.0.3 mypy-extensions==1.1.0 sympy==1.14.0 mpmath==1.3.0
uv pip install --python "$(uv run --no-sync python -c 'import sys; print(sys.executable)')" --target "$run/runtime/crystal-site" --no-deps --index-url https://pypi.org/simple \
  spglib==2.6.0 ijson==3.4.0.post0 "$portfolio/crank/software/gemmi-0.7.3-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
rc3 census.py exposed
for stage in unpack solver groups; do rc3 census.py "$stage"; done
# The smallest complete batch supplied dashes on development. The registered extension adds batch A.
rc3 sources.py cerqueira-a
for stage in batch-a groups-qa availability; do rc3 census.py "$stage"; done
sibling historical.py prepare
sibling structures.py inventory
sibling historical.py replay --workers 4
sibling historical.py score
sibling structures.py replay
rc3 historical_support/experiment.py freeze
sibling historical_support/experiment.py replay
rc3 bercx.py
rc3 dispatch.py
rc3 native.py bercx
rc3 study.py freeze
rc3 phase_repair/experiment.py freeze
rc3 study.py commit
rc3 phase_repair/experiment.py commit
rc3 study.py native
rc3 phase_repair/experiment.py native
rc3 study.py score
rc3 phase_repair/experiment.py score
rc3 results.py
rc3 historical_support/materials.py
rc3 readout/closeout.py
