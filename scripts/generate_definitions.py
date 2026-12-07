#!/usr/bin/env python3
"""Generate mVMC-1.2.0 Expert-mode definition files without mvmc_dry.out.

This script does not execute mVMC.  It only writes definition files and the
fixed initial orbital amplitudes for five benchmark ansatze.

Requirements:
    Python 3
    NumPy

Generated cases (default sizes):
    1d_chain_haldane_shastry                  N=38
    1d_chain_majumdar_ghosh                   N=36
    2d_square_z2azz13                         L=W=6, N=36
    2d_triangular_short_range_120_neel_2site  L=W=6, N=36
    2d_triangular_u1_dirac_spin_liquid        L=W=6, N=36

No stochastic-reconfiguration optimization is performed: NVMCCalMode=1 and
all orbital optimization flags are zero.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path

import numpy as np


CASE_NAMES = (
    "1d_chain_haldane_shastry",
    "1d_chain_majumdar_ghosh",
    "2d_square_z2azz13",
    "2d_triangular_short_range_120_neel_2site",
    "2d_triangular_u1_dirac_spin_liquid",
)

# A single fixed nonzero regularizer for the sparse Majumdar-Ghosh state.
# 1e-6 reproduced E/N=-3/8 in the preceding mVMC benchmarks and gives
# more numerical margin than 1e-8 or 1e-10, while remaining physically negligible.
MG_DELTA_REGULARIZER = 1.0e-6


def idx2(x: int, y: int, L: int) -> int:
    return (y % L) * L + (x % L)


def add_bond(store: dict[tuple[int, int], float], i: int, j: int, J: float) -> None:
    if i == j:
        raise ValueError("self bond is not allowed")
    a, b = sorted((i, j))
    store[(a, b)] = store.get((a, b), 0.0) + float(J)


def bonds_1d(N: int, distance: int, J: float) -> list[tuple[int, int, float]]:
    store: dict[tuple[int, int], float] = {}
    for i in range(N):
        add_bond(store, i, (i + distance) % N, J)
    return [(i, j, v) for (i, j), v in sorted(store.items())]


def bonds_2d(L: int, directions: list[tuple[int, int]], J: float) -> list[tuple[int, int, float]]:
    store: dict[tuple[int, int], float] = {}
    for y in range(L):
        for x in range(L):
            i = idx2(x, y, L)
            for dx, dy in directions:
                j = idx2(x + dx, y + dy, L)
                add_bond(store, i, j, J)
    return [(i, j, v) for (i, j), v in sorted(store.items())]


def merge_bonds(*groups: list[tuple[int, int, float]]) -> list[tuple[int, int, float]]:
    store: dict[tuple[int, int], float] = {}
    for group in groups:
        for i, j, J in group:
            add_bond(store, i, j, J)
    return [(i, j, v) for (i, j), v in sorted(store.items())]


def write_modpara(
    out: Path,
    nsite: int,
    samples: int,
    blocks: int,
    warmup: int,
    interval: int,
    seed: int,
) -> None:
    # Spin-only model: every site is a local spin, so Ncond=0.
    # NExUpdatePath=2 selects spin-exchange updates.
    # mVMC-1.2.0: NSPGaussLeg=1 disables spin projection (qp.c uses only
    # the identity beta=0 rotation).  NSPStot is intentionally omitted;
    # readdef.c defaults it to 0, and it is unused when NSPGaussLeg=1.
    text = f"""--------------------
Model_Parameters   0
--------------------
VMC_Cal_Parameters
--------------------
CDataFileHead  zvo
CParaFileHead  zqp
--------------------
NVMCCalMode    1
NLanczosMode   0
--------------------
NDataIdxStart  1
NDataQtySmp    {blocks}
--------------------
Nsite          {nsite}
Ncond          0
2Sz            0
NSPGaussLeg    1
NMPTrans       1
NSROptItrStep  1
NSROptItrSmp   1
DSROptRedCut   0.001
DSROptStaDel   0.02
DSROptStepDt   0.02
NVMCWarmUp     {warmup}
NVMCInterval   {interval}
NVMCSample     {samples}
NExUpdatePath  2
RndSeed        {seed}
NSplitSize     1
NStore         1
NSRCG          0
"""
    (out / "modpara.def").write_text(text)


def write_locspn(out: Path, nsite: int) -> None:
    with (out / "locspn.def").open("w") as fp:
        fp.write("================================\n")
        fp.write(f"NlocalSpin     {nsite}\n")
        fp.write("================================\n")
        fp.write("========i_1LocSpn_0IteElc ======\n")
        fp.write("================================\n")
        for i in range(nsite):
            fp.write(f"{i:5d} {1:6d}\n")


def write_transfer(out: Path) -> None:
    (out / "trans.def").write_text(
        "========================\n"
        "NTransfer       0\n"
        "========================\n"
        "========i_j_s_tijs======\n"
        "========================\n"
    )


def write_heisenberg_hamiltonian(out: Path, bonds: list[tuple[int, int, float]]) -> None:
    # For the spin model in mVMC Expert mode, J S_i.S_j is represented by
    # CoulombInter=-J/4, Hund=-J/2, Exchange=-J/2.
    specs = (
        ("coulombinter.def", "NCoulombInter", "================== CoulombInter ================", -0.25),
        ("hund.def", "NHund", "=============== Hund coupling ===============", -0.50),
        ("exchange.def", "NExchange", "====== ExchangeCoupling coupling ============", -0.50),
    )
    for filename, key, title, factor in specs:
        with (out / filename).open("w") as fp:
            fp.write("=============================================\n")
            fp.write(f"{key:<20s}{len(bonds)}\n")
            fp.write("=============================================\n")
            fp.write(title + "\n")
            fp.write("=============================================\n")
            for i, j, J in bonds:
                fp.write(f"{i:5d} {j:5d} {factor * J: .17e}\n")


def clean_and_normalize_pair_matrix(f: np.ndarray) -> np.ndarray:
    f = np.asarray(f, dtype=np.complex128).copy()
    scale = float(np.max(np.abs(f)))
    if not np.isfinite(scale) or scale == 0.0:
        raise ValueError("pair matrix has zero or non-finite norm")
    f /= scale
    f.real[np.abs(f.real) < 1.0e-14] = 0.0
    f.imag[np.abs(f.imag) < 1.0e-14] = 0.0
    return f


def write_orbitals(out: Path, f: np.ndarray) -> dict[str, object]:
    f = clean_and_normalize_pair_matrix(f)
    nsite = f.shape[0]
    if f.shape != (nsite, nsite):
        raise ValueError("pair matrix must be square")

    # Keep every f_ij as an independent orbital index.  This is intentionally
    # verbose, but it removes any hidden lattice-symmetry assumptions from the
    # generator.  Every optimization flag is zero.
    norb = nsite * nsite
    complex_type = int(np.max(np.abs(f.imag)) > 1.0e-12)

    with (out / "orbitalidx.def").open("w") as fp:
        fp.write("=============================================\n")
        fp.write(f"NOrbitalIdx         {norb}\n")
        fp.write(f"ComplexType          {complex_type}\n")
        fp.write("=============================================\n")
        fp.write("=============================================\n")
        for i in range(nsite):
            for j in range(nsite):
                fp.write(f"{i:5d} {j:5d} {i * nsite + j:6d}\n")
        for k in range(norb):
            fp.write(f"{k:6d} 0\n")

    with (out / "orbital_init.def").open("w") as fp:
        fp.write("=============================================\n")
        fp.write(f"NOrbitalIdx         {norb}\n")
        fp.write("=============================================\n")
        fp.write("======= i  Re[f_i]  Im[f_i] ================\n")
        fp.write("=============================================\n")
        for i in range(nsite):
            for j in range(nsite):
                z = f[i, j]
                fp.write(f"{i * nsite + j:6d} {z.real: .17e} {z.imag: .17e}\n")

    svals = np.linalg.svd(f, compute_uv=False)
    return {
        "complex_type": complex_type,
        "pair_matrix_rank_tol_1e-12": int(np.linalg.matrix_rank(f, tol=1.0e-12)),
        "pair_matrix_singular_values": [float(x) for x in svals],
    }


def write_qptrans_identity(out: Path, nsite: int) -> None:
    with (out / "qptransidx.def").open("w") as fp:
        fp.write("=============================================\n")
        fp.write("NQPTrans          1\n")
        fp.write("=============================================\n")
        fp.write("======== TrIdx_TrWeight_and_TrIdx_i_xi ======\n")
        fp.write("=============================================\n")
        fp.write("0 1.000000000000000\n")
        for i in range(nsite):
            fp.write(f"0 {i:5d} {i:5d} 1\n")


def write_namelist(out: Path) -> None:
    entries = (
        ("ModPara", "modpara.def"),
        ("LocSpin", "locspn.def"),
        ("Trans", "trans.def"),
        ("CoulombInter", "coulombinter.def"),
        ("Hund", "hund.def"),
        ("Exchange", "exchange.def"),
        ("Orbital", "orbitalidx.def"),
        ("TransSym", "qptransidx.def"),
        ("InOrbital", "orbital_init.def"),
    )
    with (out / "namelist.def").open("w") as fp:
        for key, filename in entries:
            fp.write(f"{key:>16s}  {filename}\n")


def projected_fermi_sea_from_hopping(H: np.ndarray, npart: int) -> tuple[np.ndarray, np.ndarray, float]:
    eigvals, eigvecs = np.linalg.eigh(H)
    occupied = eigvecs[:, :npart]
    f = occupied @ occupied.conj().T
    shell_gap = float(eigvals[npart] - eigvals[npart - 1])
    return f, eigvals, shell_gap


def haldane_shastry_pair(N: int) -> tuple[np.ndarray, list[int]]:
    if N % 4 != 2:
        raise ValueError("Haldane-Shastry benchmark uses N=4m+2 for a closed shell")
    m = (N - 2) // 4
    occupied_s = [0] + [s for a in range(1, m + 1) for s in (a, -a)]
    if len(occupied_s) != N // 2:
        raise AssertionError("wrong occupied momentum count")
    x = np.arange(N)
    orbitals = np.exp(2.0j * np.pi * np.outer(x, occupied_s) / N) / np.sqrt(N)
    return orbitals @ orbitals.conj().T, occupied_s


def haldane_shastry_bonds(N: int) -> list[tuple[int, int, float]]:
    bonds: list[tuple[int, int, float]] = []
    for i in range(N):
        for j in range(i + 1, N):
            distance = i - j
            J = math.pi**2 / (N * N * math.sin(math.pi * distance / N) ** 2)
            bonds.append((i, j, J))
    return bonds


def majumdar_ghosh_pair(N: int, delta0: float = MG_DELTA_REGULARIZER) -> tuple[np.ndarray, float]:
    # Literature-equivalent mean field:
    #   epsilon_k = -2 cos(2k)
    #   Delta_k   =  4 sqrt(2) cos(k) + delta0
    #   mu        = 0
    # At delta0=0 this reduces to f_k proportional to sqrt(2) cos(k), i.e.
    # the exact nearest-neighbour MG pair function.  The small nonzero delta0
    # avoids sparse-support initialization failures in mVMC.
    ks = 2.0 * np.pi * np.arange(N) / N
    eps = -2.0 * np.cos(2.0 * ks)
    gap = 4.0 * np.sqrt(2.0) * np.cos(ks) + delta0
    energy = np.hypot(eps, gap)
    fk = np.empty(N, dtype=np.float64)
    for q, (xi, de, en) in enumerate(zip(eps, gap, energy)):
        if abs(de) < 1.0e-30:
            fk[q] = 1.0 if xi < 0.0 else 0.0
        elif xi < 0.0:
            fk[q] = (en - xi) / de
        else:
            fk[q] = de / (en + xi)
    fk /= np.max(np.abs(fk))
    x = np.arange(N)
    f = np.zeros((N, N), dtype=np.complex128)
    for q, k in enumerate(ks):
        f += fk[q] * np.exp(1.0j * k * (x[:, None] - x[None, :])) / N
    return f, float(np.min(energy))


def z2azz13_pair(L: int, t: float = 1.0, delta_d: float = 1.0, delta_xy: float = 1.0) -> tuple[np.ndarray, float]:
    # Fixed, non-optimized representative point of the Z2Azz13 form:
    # epsilon_k = 2 t (cos kx + cos ky)
    # Delta_k   = Delta_d (cos kx - cos ky) + Delta_xy sin(2kx) sin(2ky)
    N = L * L
    values: list[tuple[float, float, float, float, float, float]] = []
    for nx in range(L):
        kx = 2.0 * np.pi * nx / L
        for ny in range(L):
            ky = 2.0 * np.pi * ny / L
            eps = 2.0 * t * (np.cos(kx) + np.cos(ky))
            gap = delta_d * (np.cos(kx) - np.cos(ky)) + delta_xy * np.sin(2.0 * kx) * np.sin(2.0 * ky)
            energy = float(np.hypot(eps, gap))
            if abs(gap) > 1.0e-14:
                fk = (energy - eps) / gap if eps < 0.0 else gap / (energy + eps)
            else:
                fk = 1.0 if eps < 0.0 else 0.0
            values.append((kx, ky, eps, gap, energy, fk))

    scale = max(abs(v[5]) for v in values) or 1.0
    coords = [(i % L, i // L) for i in range(N)]
    f = np.zeros((N, N), dtype=np.complex128)
    for kx, ky, _eps, _gap, _energy, fk in values:
        fk /= scale
        for i, (xi, yi) in enumerate(coords):
            for j, (xj, yj) in enumerate(coords):
                f[i, j] += fk * np.exp(1.0j * (kx * (xi - xj) + ky * (yi - yj))) / N
    return f, min(v[4] for v in values)


def triangular_2site_sign(x: int, direction: tuple[int, int]) -> float:
    # 2x1 real gauge used in the preceding benchmark:
    # e1=(1,0): +1
    # e2=(0,1): (-1)^x
    # e3=(-1,1): (-1)^x
    if direction == (1, 0):
        return 1.0
    if direction in ((0, 1), (-1, 1)):
        return 1.0 if x % 2 == 0 else -1.0
    raise ValueError(f"unsupported triangular direction {direction}")


def triangular_projected_fermion_pair(L: int, twist_x: int = -1, twist_y: int = 1) -> tuple[np.ndarray, np.ndarray, float]:
    # Real NN hopping with 2x1 sign structure.  The boundary twists are
    # [A,P] by default; L=6 is a closed-shell choice for the DSL benchmark.
    N = L * L
    H = np.zeros((N, N), dtype=np.complex128)
    for y in range(L):
        for x in range(L):
            i = idx2(x, y, L)
            for dx, dy in ((1, 0), (0, 1), (-1, 1)):
                xx = x + dx
                yy = y + dy
                amp = triangular_2site_sign(x, (dx, dy))
                if xx < 0 or xx >= L:
                    amp *= twist_x
                if yy < 0 or yy >= L:
                    amp *= twist_y
                j = idx2(xx, yy, L)
                H[i, j] += amp
                H[j, i] += amp
    return projected_fermi_sea_from_hopping(H, N // 2)


def validate_size(case_name: str, nsite: int, L: int | None = None, W: int | None = None) -> None:
    if nsite < 36:
        raise ValueError(f"{case_name}: Nsite must be >= 36")
    if nsite % 2:
        raise ValueError(f"{case_name}: Nsite must be even")
    if case_name.startswith("2d_triangular_") and nsite % 3:
        raise ValueError(f"{case_name}: triangular Nsite must be a multiple of 3")
    if case_name.startswith("2d_"):
        if L is None or W is None or L != W:
            raise ValueError(f"{case_name}: 2D benchmark requires L=W")
        if L * W != nsite:
            raise ValueError(f"{case_name}: inconsistent L, W, Nsite")


def case_definition(case_name: str) -> tuple[int, np.ndarray, list[tuple[int, int, float]], dict[str, object]]:
    if case_name == "1d_chain_haldane_shastry":
        N = 38
        validate_size(case_name, N)
        f, occupied_s = haldane_shastry_pair(N)
        bonds = haldane_shastry_bonds(N)
        meta = {
            "geometry": "1D periodic chain",
            "Nsite": N,
            "ansatz": "Gutzwiller-projected half-filled Fermi sea",
            "occupied_momentum_integers": occupied_s,
            "hamiltonian": "Haldane-Shastry",
            "exact_finite_size_energy_per_site": -math.pi**2 * (1.0 + 5.0 / N**2) / 24.0,
        }
        return N, f, bonds, meta

    if case_name == "1d_chain_majumdar_ghosh":
        N = 36
        validate_size(case_name, N)
        f, min_bdg = majumdar_ghosh_pair(N)
        bonds = merge_bonds(bonds_1d(N, 1, 1.0), bonds_1d(N, 2, 0.5))
        meta = {
            "geometry": "1D periodic chain",
            "Nsite": N,
            "ansatz": "Majumdar-Ghosh projected BCS representation",
            "hamiltonian": "J1-J2 chain, J1=1, J2=0.5",
            "Delta_regularizer": MG_DELTA_REGULARIZER,
            "min_BdG_energy": min_bdg,
            "exact_energy_per_site": -0.375,
        }
        return N, f, bonds, meta

    if case_name == "2d_square_z2azz13":
        L = W = 6
        N = L * W
        validate_size(case_name, N, L, W)
        f, min_bdg = z2azz13_pair(L, 1.0, 1.0, 1.0)
        bonds = merge_bonds(
            bonds_2d(L, [(1, 0), (0, 1)], 1.0),
            bonds_2d(L, [(1, 1), (1, -1)], 0.5),
        )
        meta = {
            "geometry": "square L=W=6",
            "Nsite": N,
            "ansatz": "fixed non-optimized Z2Azz13 representative",
            "hamiltonian": "square J1-J2, J1=1, J2=0.5",
            "t": 1.0,
            "Delta_x2_minus_y2": 1.0,
            "Delta_xy": 1.0,
            "min_BdG_energy": min_bdg,
            "note": "The cited 6x6 literature energy uses optimized amplitudes; this fixed point is not expected to reproduce it exactly.",
        }
        return N, f, bonds, meta

    if case_name == "2d_triangular_short_range_120_neel_2site":
        L = W = 6
        N = L * W
        validate_size(case_name, N, L, W)
        f, eigvals, shell_gap = triangular_projected_fermion_pair(L, -1, 1)
        bonds = bonds_2d(L, [(1, 0), (0, 1), (-1, 1)], 1.0)
        meta = {
            "geometry": "triangular L=W=6",
            "Nsite": N,
            "ansatz": "2x1-unit-cell mu=0 projected NN-fermion state used for the short-range 120-degree triangular benchmark",
            "hamiltonian": "triangular nearest-neighbour Heisenberg, J=1",
            "mean_field_boundary_condition": "[A,P]",
            "finite_shell_gap": shell_gap,
            "mean_field_eigenvalues": [float(x) for x in eigvals],
            "note": "This is the one-Pfaffian mu=0 benchmark state used previously; the exact torus equal-weight short-range RVB requires a sum over boundary sectors.",
        }
        return N, f, bonds, meta

    if case_name == "2d_triangular_u1_dirac_spin_liquid":
        L = W = 6
        N = L * W
        validate_size(case_name, N, L, W)
        f, eigvals, shell_gap = triangular_projected_fermion_pair(L, -1, 1)
        bonds = merge_bonds(
            bonds_2d(L, [(1, 0), (0, 1), (-1, 1)], 1.0),
            bonds_2d(L, [(1, 1), (2, -1), (1, -2)], 0.125),
        )
        meta = {
            "geometry": "triangular L=W=6",
            "Nsite": N,
            "ansatz": "gapless U(1) Dirac spin liquid, real NN hopping with pi flux through half the triangles",
            "hamiltonian": "triangular J1-J2, J1=1, J2=1/8",
            "mean_field_boundary_condition": "[A,P]",
            "finite_shell_gap": shell_gap,
            "mean_field_eigenvalues": [float(x) for x in eigvals],
            "literature_6x6_p0_energy_per_site": -0.501788,
        }
        return N, f, bonds, meta

    raise ValueError(f"unknown case: {case_name}")


def generate_case(
    root: Path,
    case_name: str,
    samples: int,
    blocks: int,
    warmup: int,
    interval: int,
    seed: int,
    force: bool,
) -> Path:
    out = root / case_name
    if out.exists():
        if not force:
            raise FileExistsError(f"{out} already exists; use --force to replace it")
        shutil.rmtree(out)
    out.mkdir(parents=True)

    nsite, f, bonds, meta = case_definition(case_name)
    write_modpara(out, nsite, samples, blocks, warmup, interval, seed)
    write_locspn(out, nsite)
    write_transfer(out)
    write_heisenberg_hamiltonian(out, bonds)
    orbital_meta = write_orbitals(out, f)
    write_qptrans_identity(out, nsite)
    write_namelist(out)

    meta.update(orbital_meta)
    meta.update(
        {
            "case_name": case_name,
            "NVMCCalMode": 1,
            "mVMC_target_version": "1.2.0",
            "spin_projection": "off (NSPGaussLeg=1; NSPStot omitted)",
            "orbital_optimization_flags": 0,
            "samples_per_block": samples,
            "blocks": blocks,
            "warmup": warmup,
            "interval": interval,
            "seed": seed,
            "generator": "generate_definitions.py (pure Python/NumPy; no mvmc_dry.out or vmc.out invoked)",
        }
    )
    (out / "case_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    return out


def write_root_manifest(root: Path, generated: list[str]) -> None:
    lines = [
        "mVMC fixed-wave-function definition files",
        "",
        "Generated entirely by generate_definitions.py; mvmc_dry.out and vmc.out are not called.",
        "Target input format: mVMC-1.2.0 Expert mode.",
        "Spin projection is OFF: NSPGaussLeg=1; NSPStot is omitted.",
        "Run the calculations separately with run_vmc.sh.",
        "",
        "Cases:",
    ]
    lines += [f"  - {name}" for name in generated]
    lines += [
        "",
        f"Majumdar-Ghosh fixed Delta regularizer: {MG_DELTA_REGULARIZER:.1e}",
        "All 2D cases use L=W=6 (36 sites).",
        "Triangular cases therefore satisfy both even-N and N divisible by 3.",
        "",
    ]
    (root / "GENERATED_CASES.txt").write_text("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-root", type=Path, default=Path("mvmc_definitions"))
    parser.add_argument("--cases", nargs="+", choices=CASE_NAMES, default=list(CASE_NAMES))
    parser.add_argument("--samples", type=int, default=5000, help="NVMCSample per block")
    parser.add_argument("--blocks", type=int, default=4, help="NDataQtySmp")
    parser.add_argument("--warmup", type=int, default=300, help="NVMCWarmUp")
    parser.add_argument("--interval", type=int, default=1, help="NVMCInterval")
    parser.add_argument("--seed", type=int, default=24681357, help="base random seed")
    parser.add_argument("--force", action="store_true", help="replace existing case directories")
    args = parser.parse_args()

    if args.samples <= 0 or args.blocks <= 0 or args.warmup <= 0 or args.interval <= 0:
        parser.error("samples, blocks, warmup, and interval must be positive")

    args.out_root.mkdir(parents=True, exist_ok=True)
    generated: list[str] = []
    for offset, case_name in enumerate(args.cases):
        out = generate_case(
            args.out_root,
            case_name,
            args.samples,
            args.blocks,
            args.warmup,
            args.interval,
            args.seed + 97 * offset,
            args.force,
        )
        generated.append(case_name)
        print(out)

    write_root_manifest(args.out_root, generated)


if __name__ == "__main__":
    main()
