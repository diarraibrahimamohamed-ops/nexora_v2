"""Local RNA secondary-structure prediction with ViennaRNA.

This module replaces the remote RNA-FM (Tamarind Bio) call on the local execution
path: it needs no API key, no network access and no GPU. Two binaries from the
ViennaRNA package are used:

* ``RNAfold`` for a global folding of short and medium sequences, with the
  minimum free energy structure, the ensemble free energy, the centroid
  structure, the frequency of the MFE structure in the ensemble and the
  ensemble diversity;
* ``RNALfold`` for long sequences, where a local folding window keeps memory in
  O(n + L^2) instead of the cubic global folding cost.

The output is a thermodynamic prediction. It is not an experimentally measured
structure, and agreement between RNA-FM and ViennaRNA is not assumed: the two
methods answer different questions (learned model versus nearest-neighbour
thermodynamics) and must be compared on RNAs with reference structures before any
replacement is described as validated.

ViennaRNA: Lorenz et al., ViennaRNA Package 2.0, Algorithms Mol Biol 2011,
https://doi.org/10.1186/1748-7188-6-26
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

MAX_RNA_NT = 10_000
GLOBAL_MODE_MAX_NT = 800
DEFAULT_LOCAL_SPAN = 150
DEFAULT_TEMPERATURE_C = 37.0
DEFAULT_TIMEOUT_SECONDS = 120.0
ARTIFACT_FILENAME = "rna_secondary_structure.json"

INTERPRETATION_SCOPE = (
    "Prédiction thermodynamique de structure secondaire ARN (ViennaRNA, hors ligne). "
    "Résultat informatique, non mesuré expérimentalement ; ne remplace pas une structure "
    "de référence et ne prouve aucune fonction biologique."
)

_PAIR = re.compile(r"^([.()\[\]{}]+)\s+\(\s*(-?\d+(?:\.\d+)?)\s*\)\s*$")
_LOCAL_PAIR = re.compile(r"^([.()\[\]{}]+)\s+\(\s*(-?\d+(?:\.\d+)?)\s*\)\s+(\d+)\s*$")
_BARE_ENERGY = re.compile(r"^([.()\[\]{}]*)\s*\(\s*(-?\d+(?:\.\d+)?)\s*\)\s*$")
_ENSEMBLE = re.compile(r"\[\s*(-?\d+(?:\.\d+)?)\s*\]")
_CENTROID = re.compile(r"^([.()]+)\s*\{\s*(-?\d+(?:\.\d+)?)\s+d\s*=\s*(-?\d+(?:\.\d+)?)\s*\}")
_ENSEMBLE_STATS = re.compile(
    r"frequency of mfe structure in ensemble\s+(-?\d+(?:\.\d+)?)\s*;\s*"
    r"ensemble diversity\s+(-?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


class ViennaEngineError(RuntimeError):
    """Raised when the local engine is missing or returns an unusable answer."""


def normalize_sequence(raw_sequence: str) -> Tuple[Optional[str], Optional[str]]:
    """Return the normalized RNA sequence and an error message, if any."""
    original = "".join((raw_sequence or "").split()).upper()
    if len(original) < 4:
        return None, "Séquence ARN trop courte (minimum 4 nucléotides)."
    if len(original) > MAX_RNA_NT:
        return None, f"Séquence ARN trop longue ({MAX_RNA_NT} nucléotides maximum)."
    if set(original) - set("ACGUT"):
        return None, "Séquence invalide : seules les bases A/C/G/U/T sont acceptées."
    return original.replace("T", "U"), None


def select_mode(sequence_length: int, requested_mode: str = "auto",
                global_max_nt: int = GLOBAL_MODE_MAX_NT) -> str:
    """Pick the folding mode: ``rnafold`` (global) or ``rnalfold`` (local)."""
    mode = (requested_mode or "auto").strip().lower()
    if mode in {"rnafold", "rnalfold"}:
        return mode
    return "rnafold" if sequence_length <= max(global_max_nt, 60) else "rnalfold"


def engine_available(rnafold_bin: str = "RNAfold") -> bool:
    """True when the given folding binary is on the PATH of this process."""
    return shutil.which(rnafold_bin) is not None


def engine_binary_for_length(
    sequence_length: int,
    rnafold_bin: str = "RNAfold",
    rnalfold_bin: str = "RNALfold",
    global_max_nt: int = GLOBAL_MODE_MAX_NT,
) -> str:
    """Return the binary that the normalizer will run for this sequence length."""
    if select_mode(sequence_length, "auto", global_max_nt) == "rnafold":
        return rnafold_bin
    return rnalfold_bin


def engine_available_for_length(
    sequence_length: int,
    rnafold_bin: str = "RNAfold",
    rnalfold_bin: str = "RNALfold",
    global_max_nt: int = GLOBAL_MODE_MAX_NT,
) -> bool:
    """True when the binary the selected mode needs is on the PATH."""
    binary = engine_binary_for_length(sequence_length, rnafold_bin, rnalfold_bin, global_max_nt)
    return shutil.which(binary) is not None


def engine_version(rnafold_bin: str = "RNAfold", timeout_seconds: float = 10.0) -> Optional[str]:
    """Version string reported by RNAfold, or None when it cannot be read."""
    try:
        completed = subprocess.run(
            [rnafold_bin, "--version"],
            capture_output=True, text=True, timeout=timeout_seconds, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    output = (completed.stdout or "") + (completed.stderr or "")
    match = re.search(r"(?:RNAfold|RNALfold)\s+(\d+(?:\.\d+)*)", output)
    return match.group(1) if match else None


def parse_rnafold_report(stdout: str) -> Dict[str, Any]:
    """Parse the stdout of ``RNAfold -p --noPS`` into structured fields."""
    lines = [line for line in (stdout or "").splitlines() if line.strip()]
    if len(lines) < 2:
        raise ViennaEngineError("Sortie RNAfold inattendue : moins de deux lignes exploitables.")
    sequence = lines[0].strip()
    match = _PAIR.match(lines[1].strip())
    if not match:
        raise ViennaEngineError("Sortie RNAfold inattendue : structure minimale illisible.")
    result: Dict[str, Any] = {
        "sequence": sequence,
        "structure": match.group(1),
        "mfe_kcal_per_mol": float(match.group(2)),
    }
    for line in lines[2:]:
        stripped = line.strip()
        ensemble = _ENSEMBLE.search(stripped)
        if ensemble:
            result["ensemble_free_energy_kcal_per_mol"] = float(ensemble.group(1))
            continue
        centroid = _CENTROID.match(stripped)
        if centroid:
            result["centroid_structure"] = centroid.group(1)
            result["centroid_energy_kcal_per_mol"] = float(centroid.group(2))
            result["centroid_distance"] = float(centroid.group(3))
            continue
        stats = _ENSEMBLE_STATS.search(stripped)
        if stats:
            result["mfe_frequency_in_ensemble"] = float(stats.group(1))
            result["ensemble_diversity"] = float(stats.group(2))
    return result


def parse_rnalfold_report(stdout: str) -> Dict[str, Any]:
    """Parse the stdout of ``RNALfold`` into local structures plus a global MFE."""
    lines = [line for line in (stdout or "").splitlines() if line.strip()]
    local: List[Dict[str, Any]] = []
    whole_sequence: Optional[str] = None
    whole_mfe: Optional[float] = None
    whole_structure: Optional[str] = None
    seen_sequence = False
    for line in lines:
        stripped = line.strip()
        if not seen_sequence and re.fullmatch(r"[ACGUT]+", stripped):
            whole_sequence = stripped
            seen_sequence = True
            continue
        if seen_sequence:
            bare = _BARE_ENERGY.match(stripped)
            if bare:
                whole_structure = bare.group(1)
                whole_mfe = float(bare.group(2))
            continue
        local_match = _LOCAL_PAIR.match(stripped)
        if local_match:
            local.append({
                "structure": local_match.group(1),
                "energy_kcal_per_mol": float(local_match.group(2)),
                "start_position": int(local_match.group(3)),
            })
    if not lines:
        # A valid sequence with no locally stable pair (e.g. poly-A) can yield an
        # empty report; that is a reason to record no structure, not a failure.
        return {"local_structures": []}
    if not local and whole_mfe is None:
        raise ViennaEngineError("Sortie RNALfold inattendue : aucune structure locale exploitable.")
    result: Dict[str, Any] = {"local_structures": local}
    if whole_sequence is not None:
        result["sequence"] = whole_sequence
    if whole_structure is not None:
        result["structure"] = whole_structure
    if whole_mfe is not None:
        result["mfe_kcal_per_mol"] = whole_mfe
    return result


def _run_local_engine(binary: str, args: List[str], stdin_text: str,
                      timeout_seconds: float,
                      cwd: Optional[str] = None) -> Tuple[Optional[str], Optional[str]]:
    if shutil.which(binary) is None:
        return None, (
            f"Moteur local ViennaRNA indisponible : {Path(binary).name} est introuvable. "
            "Aucune clé API ni connexion réseau n'est utilisée par ce module."
        )
    try:
        completed = subprocess.run(
            [binary, *args],
            input=stdin_text, capture_output=True, text=True,
            timeout=timeout_seconds, check=False,
            cwd=cwd,
        )
    except subprocess.TimeoutExpired:
        return None, f"Délai dépassé ({int(timeout_seconds)} s) pendant l'exécution de {Path(binary).name}."
    except OSError as exc:
        return None, f"Impossible d'exécuter {Path(binary).name} ({type(exc).__name__})."
    if completed.returncode != 0:
        stderr = (completed.stderr or "").strip()[:400]
        return None, f"{Path(binary).name} a échoué (code {completed.returncode}) : {stderr or 'sans message'}"
    return completed.stdout, None


def _preview(result: Dict[str, Any], mode: str, version: Optional[str],
             sequence_length: int) -> str:
    lines = [
        f"Moteur : ViennaRNA {'RNAfold' if mode == 'rnafold' else 'RNALfold'}"
        + (f" {version}" if version else "") + " (local, hors ligne)",
        f"Longueur : {sequence_length} nucléotides",
    ]
    if mode == "rnafold":
        lines.append(f"Structure MFE : {result.get('structure', '')}")
        lines.append(f"Énergie libre minimale : {result.get('mfe_kcal_per_mol')} kcal/mol")
        if "ensemble_free_energy_kcal_per_mol" in result:
            lines.append(f"Énergie libre de l'ensemble : {result['ensemble_free_energy_kcal_per_mol']} kcal/mol")
        if "mfe_frequency_in_ensemble" in result:
            lines.append(f"Fréquence de la structure MFE dans l'ensemble : {result['mfe_frequency_in_ensemble']}")
        if "ensemble_diversity" in result:
            lines.append(f"Diversité de l'ensemble : {result['ensemble_diversity']}")
    else:
        local = result.get("local_structures") or []
        lines.append(f"Structures locales détectées : {len(local)}")
        for item in local[:10]:
            lines.append(
                f"  position {item['start_position']} : {item['structure']} "
                f"({item['energy_kcal_per_mol']} kcal/mol)"
            )
        if local and len(local) > 10:
            lines.append(f"  … {len(local) - 10} autres structures locales dans l'artefact JSON")
        if "mfe_kcal_per_mol" in result:
            lines.append(f"MFE globale : {result['mfe_kcal_per_mol']} kcal/mol")
    lines.append(INTERPRETATION_SCOPE)
    return "\n".join(lines)


def build_vienna_secondary_structure(
    rna_sequence: str,
    output_dir: str,
    *,
    mode: str = "auto",
    temperature_c: float = DEFAULT_TEMPERATURE_C,
    local_span_nt: int = DEFAULT_LOCAL_SPAN,
    global_max_nt: int = GLOBAL_MODE_MAX_NT,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    rnafold_bin: str = "RNAfold",
    rnalfold_bin: str = "RNALfold",
) -> Tuple[Optional[str], Optional[str], Dict[str, Any]]:
    """Predict an RNA secondary structure locally.

    Returns ``(artifact_path, error, metadata)``. The artifact is a JSON document
    holding the structure, the energies, the parameters actually used and the
    input digest, so a third party can replay the run.
    """
    original = "".join((rna_sequence or "").split()).upper()
    sequence, error = normalize_sequence(original)
    if error or not sequence:
        return None, error, {}

    selected_mode = select_mode(len(sequence), mode, global_max_nt)
    span = int(max(20, min(local_span_nt, 5000)))
    temperature = float(temperature_c)

    workdir = Path(output_dir)
    workdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=workdir, prefix="vienna_") as sandbox:
        if selected_mode == "rnafold":
            binary = rnafold_bin
            args = ["-p", "--noPS", "--noDP", "--temp", f"{temperature:.1f}"]
            stdout, error = _run_local_engine(
                binary, args, sequence + "\n", timeout_seconds, cwd=sandbox
            )
            if error:
                return None, error, {}
            try:
                parsed = parse_rnafold_report(stdout or "")
            except ViennaEngineError as exc:
                return None, str(exc), {}
        else:
            binary = rnalfold_bin
            args = ["-L", str(span), "--temp", f"{temperature:.1f}"]
            stdout, error = _run_local_engine(
                binary, args, sequence + "\n", timeout_seconds, cwd=sandbox
            )
            if error:
                return None, error, {}
            try:
                parsed = parse_rnalfold_report(stdout or "")
            except ViennaEngineError as exc:
                return None, str(exc), {}

    input_sha256 = hashlib.sha256(sequence.encode("ascii")).hexdigest()
    version = engine_version(binary, timeout_seconds=10.0)
    artifact: Dict[str, Any] = {
        "engine": {
            "name": "ViennaRNA",
            "binary": Path(binary).name,
            "version": version,
            "mode": selected_mode,
            "network_required": False,
            "api_key_required": False,
        },
        "parameters": {
            "temperature_c": temperature,
            "local_span_nt": span if selected_mode == "rnalfold" else None,
            "global_mode_max_nt": int(global_max_nt),
            "timeout_seconds": float(timeout_seconds),
        },
        "input": {
            "sequence": sequence,
            "length": len(sequence),
            "sha256": input_sha256,
            "t_to_u_normalized": original != sequence,
        },
        "result": parsed,
        "interpretation": {
            "scope": INTERPRETATION_SCOPE,
            "experimentally_validated": False,
            "rna_fm_equivalence_assumed": False,
        },
    }
    artifact_path = workdir / ARTIFACT_FILENAME
    artifact_path.write_text(json.dumps(artifact, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    metadata: Dict[str, Any] = {
        "method": f"ViennaRNA {Path(binary).name}" + (f" {version}" if version else "") + " (local)",
        "engine": "vienna-rna",
        "engine_version": version,
        "mode": selected_mode,
        "sequence_length": len(sequence),
        "input_sha256": input_sha256,
        "input_t_to_u_normalized": original != sequence,
        "temperature_c": temperature,
        "local_span_nt": span if selected_mode == "rnalfold" else None,
        "artifact_filename": artifact_path.name,
        "artifact_format": "json",
        "artifact_sha256": hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
        "preview": _preview(parsed, selected_mode, version, len(sequence)),
        "interpretation_scope": INTERPRETATION_SCOPE,
        "network_required": False,
        "api_key_required": False,
    }
    if "mfe_kcal_per_mol" in parsed:
        metadata["mfe_kcal_per_mol"] = parsed["mfe_kcal_per_mol"]
    if "structure" in parsed:
        metadata["structure"] = parsed["structure"]
    if selected_mode == "rnalfold":
        metadata["local_structure_count"] = len(parsed.get("local_structures") or [])
    return str(artifact_path), None, metadata
