#!/usr/bin/env bash
set -euo pipefail

# Run mVMC-1.2.0 jobs from already generated Expert-mode definition directories.
# This script never generates/edits definition files.
#
# Usage examples:
#   VMC_BIN=/path/to/vmc.out ./run_vmc.sh mvmc_definitions
#   MPI_NP=4 VMC_BIN=/path/to/vmc.out ./run_vmc.sh mvmc_definitions \
#       2d_triangular_u1_dirac_spin_liquid
#
# Environment variables:
#   VMC_BIN          path/name of vmc.out (default: vmc.out from PATH)
#   OMP_NUM_THREADS  OpenMP threads per MPI rank (default: 1)
#   MPI_NP           MPI ranks (default: 1)
#   MPIEXEC           MPI launcher when MPI_NP>1 (default: mpiexec)

ROOT=${1:-mvmc_definitions}
shift || true

VMC_BIN=${VMC_BIN:-vmc.out}
OMP_NUM_THREADS=${OMP_NUM_THREADS:-1}
MPI_NP=${MPI_NP:-1}
MPIEXEC=${MPIEXEC:-mpiexec}
export OMP_NUM_THREADS

# Resolve vmc.out before changing directories.
if [[ "$VMC_BIN" == */* ]]; then
    if [[ ! -x "$VMC_BIN" ]]; then
        echo "error: VMC_BIN is not executable: $VMC_BIN" >&2
        exit 2
    fi
    VMC_BIN=$(cd "$(dirname "$VMC_BIN")" && pwd)/$(basename "$VMC_BIN")
else
    VMC_BIN=$(command -v "$VMC_BIN" || true)
    if [[ -z "$VMC_BIN" ]]; then
        echo "error: vmc.out not found; set VMC_BIN=/path/to/vmc.out" >&2
        exit 2
    fi
fi

if [[ ! -d "$ROOT" ]]; then
    echo "error: definition root does not exist: $ROOT" >&2
    exit 2
fi
ROOT=$(cd "$ROOT" && pwd)

DEFAULT_CASES=(
    1d_chain_haldane_shastry
    1d_chain_majumdar_ghosh
    2d_square_z2azz13
    2d_triangular_short_range_120_neel_2site
    2d_triangular_u1_dirac_spin_liquid
)

if (($# > 0)); then
    CASES=("$@")
else
    CASES=("${DEFAULT_CASES[@]}")
fi

for case_name in "${CASES[@]}"; do
    case_dir="$ROOT/$case_name"
    if [[ ! -f "$case_dir/namelist.def" ]]; then
        echo "error: $case_dir/namelist.def not found" >&2
        exit 2
    fi

    echo "=== $case_name ==="
    (
        cd "$case_dir"
        mkdir -p output
        if (( MPI_NP > 1 )); then
            "$MPIEXEC" -n "$MPI_NP" "$VMC_BIN" -e namelist.def > vmc_run.log 2>&1
        else
            "$VMC_BIN" -e namelist.def > vmc_run.log 2>&1
        fi
    )
    echo "finished: $case_dir/vmc_run.log"
done
