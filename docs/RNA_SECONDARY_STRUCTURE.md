# RNA secondary structure — local ViennaRNA engine

The RNA secondary-structure workflow runs a local ViennaRNA binary. It needs no
API key, no network access and no GPU. This replaces the previous remote
RNA-FM call on the Tamarind Bio provider for this workflow.

## What runs

| Sequence length | Binary | Mode |
|---|---|---|
| ≤ `VIENNA_GLOBAL_MAX_NT` (default 800 nt) | `RNAfold -p --noPS --noDP` | global folding |
| > `VIENNA_GLOBAL_MAX_NT` | `RNALfold -L <span>` | local folding windows |

`RNALfold` keeps memory in O(n + L²) for a window of length L
(`VIENNA_LOCAL_SPAN`, default 150 nt), which is what makes long viral sequences
tractable; the mode can be forced through the `mode` argument of
`build_vienna_secondary_structure()`.

The sequence is passed on standard input, never on the command line. `T` is
normalised to `U` before folding and the normalisation is recorded. Both
binaries run inside a per-job temporary directory, and `--noDP` suppresses the
dot-plot file so no shared file is written in the worker's working directory.

## What is stored

The job writes `rna_secondary_structure.json` containing:

- the engine, binary and version (`RNAfold --version`), the mode and whether
  network or API key were used (both `false`);
- the parameters actually applied: temperature, and the local span in
  `rnalfold` mode;
- the input sequence, its length and SHA-256;
- the result: dot-bracket structure, MFE in kcal/mol, and in global mode the
  ensemble free energy, the centroid structure and its distance, the frequency of
  the MFE structure in the ensemble and the ensemble diversity; in local mode
  the list of local structures with their start position and energy;
- an explicit interpretation block.

The job `metadata_json` repeats the readable summary (`preview`) and the
artifact SHA-256 so the report can be checked against the file.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `VIENNA_RNAFOLD_BIN` | `RNAfold` | global folding binary |
| `VIENNA_RNALFOLD_BIN` | `RNALfold` | local folding binary |
| `VIENNA_GLOBAL_MAX_NT` | `800` | above this length the local mode is chosen |
| `VIENNA_LOCAL_SPAN` | `150` | folding window length for `RNALfold` |
| `VIENNA_TEMPERATURE_C` | `37.0` | folding temperature recorded in the artifact |
| `VIENNA_TIMEOUT_SECONDS` | `120` | subprocess timeout |

When the binary selected for the sequence length is absent, the submission
endpoint answers `503` with an explicit message naming it: the workflow fails
closed rather than falling back to a remote service.

Debian ships `vienna-rna` in its `non-free` component (the ViennaRNA licence is
not DFSG-free), so the backend image enables that component to install it.

## Scientific limits

A ViennaRNA output is a **thermodynamic prediction**, not a measured structure.
It must not be presented as experimental data, and it does not prove any
biological function.

RNA-FM and ViennaRNA do not answer the same question: one is a learned model,
the other a nearest-neighbour thermodynamic model. Their predictions will not
agree everywhere. Comparing the two on RNAs that have experimentally determined
structures is a validation step that has not been done here and must be done
before any replacement is described as equivalent.

## What this does not do

- It does not produce 3D coordinates or a PDB file; `RNAfold`/`RNALfold` return a
  secondary structure only, so this cannot feed a docking receptor.
- It does not compute base-pair probability tables beyond the ensemble summary
  terms parsed from the RNAfold report.
- It does not call `RNAplfold`; long-sequence local pairing probabilities remain
  a follow-up.
