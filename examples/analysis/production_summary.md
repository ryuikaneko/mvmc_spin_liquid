# mVMC result summary

Definition root: `/Users/rk/Desktop/examples/mvmc_definitions`

SEM is the standard error across independent `zvo_out_NNN.dat` data sets. If only one block is present, SEM is left blank.

| case | status | Nsite | blocks | E total | SEM | E/site | SEM/site | reference E/site | delta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1d_chain_haldane_shastry | OK | 38 | 4/4 | -15.6809833083 | 0 | -0.412657455482 | 0 | -0.412657455482 | -1.83187e-15 |
| 1d_chain_majumdar_ghosh | OK | 36 | 4/4 | -13.5 | 0 | -0.375 | 0 | -0.375 | 0 |
| 2d_square_z2azz13 | OK | 36 | 4/4 | -17.7394403143 | 0.016697 | -0.492762230953 | 0.000463805 |  |  |
| 2d_triangular_short_range_120_neel_2site | OK | 36 | 4/4 | -18.9852674792 | 0.0127198 | -0.527368541089 | 0.000353327 |  |  |
| 2d_triangular_u1_dirac_spin_liquid | OK | 36 | 4/4 | -18.0713972778 | 0.0027466 | -0.501983257717 | 7.62944e-05 | -0.501788 | -0.000195258 |

## Status notes

- `OK`: expected output blocks were found and the run log, if present, finished normally.
- `OK_WITH_WARNINGS`: output is complete but `vmc_run.log` contains warning/NaN text; inspect the log.
- `PARTIAL`: fewer output blocks than requested were found.
- `NO_OUTPUT`: no readable `zvo_out_NNN.dat` was found.
- `LOG_INCOMPLETE`: output exists but `vmc_run.log` does not contain `Finish calculation.`.
- `INVALID`: at least one output file could not be parsed.
