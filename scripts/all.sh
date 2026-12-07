#!/usr/bin/env bash
set -euo pipefail

python generate_definitions.py --force

MPI_NP=8 \
OMP_NUM_THREADS=1 \
MPIEXEC=mpirun \
VMC_BIN=./vmc.out \
  ./run_vmc.sh mvmc_definitions

python summarize_results.py mvmc_definitions \
  --out-dir analysis --prefix production
