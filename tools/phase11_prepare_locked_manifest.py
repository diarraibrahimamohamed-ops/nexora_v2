#!/usr/bin/env python3
"""Freeze Phase-10 inputs and every ligand artifact for a Phase-11 campaign."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

REQUIRED_TARGET_KEYS = ("target", "receptor_pdbqt", "ligands_csv", "pocket")
POCKET_KEYS = ("center_x", "center_y", "center_z", "size_x", "size_y", "size_z")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def confined_file(root: Path, relative: str, label: str) -> Path:
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"{label}: path escapes dataset root: {relative}") from exc
    if not candidate.is_file():
        raise FileNotFoundError(f"{label}: input file missing: {relative}")
    return candidate


def load_ligands(csv_path: Path, dataset_root: Path, target: str) -> list[dict[str, Any]]:
    with csv_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    required = {"ligand_id", "active", "pdbqt"}
    if not rows or not required.issubset(rows[0].keys()):
        raise ValueError(f"{target}: ligand CSV requires columns {sorted(required)}")
    frozen: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        ligand_id = str(row["ligand_id"]).strip()
        active = str(row["active"]).strip()
        if not ligand_id or ligand_id in seen:
            raise ValueError(f"{target}: empty or duplicate ligand_id: {ligand_id!r}")
        if active not in {"0", "1"}:
            raise ValueError(f"{target}/{ligand_id}: active must be 0 or 1")
        seen.add(ligand_id)
        ligand_path = confined_file(dataset_root, str(row["pdbqt"]), f"{target}/{ligand_id}")
        frozen.append({
            "ligand_id": ligand_id,
            "active": active,
            "pdbqt": str(row["pdbqt"]),
            "pdbqt_sha256": sha256(ligand_path),
        })
    return frozen


def build_locked_manifest(template: dict[str, Any], pockets: dict[str, Any],
                          dataset_root: Path, template_path: Path,
                          pockets_path: Path) -> dict[str, Any]:
    root = dataset_root.resolve()
    pocket_records = pockets.get("targets")
    if not isinstance(pocket_records, list):
        raise ValueError("pockets.targets must be a list")
    pocket_by_target: dict[str, Any] = {}
    for record in pocket_records:
        target = str(record.get("target", ""))
        if not target or target in pocket_by_target:
            raise ValueError(f"empty or duplicate pocket target: {target!r}")
        pocket_by_target[target] = record.get("selected_pocket")

    targets = template.get("targets")
    if not isinstance(targets, list) or not targets:
        raise ValueError("template.targets must be non-empty")
    locked_targets = []
    seen_targets: set[str] = set()
    for target in targets:
        for key in REQUIRED_TARGET_KEYS:
            if key not in target:
                raise ValueError(f"target missing key: {key}")
        target_id = str(target["target"])
        if not target_id or target_id in seen_targets:
            raise ValueError(f"empty or duplicate target: {target_id!r}")
        seen_targets.add(target_id)
        pocket = pocket_by_target.get(target_id)
        if not isinstance(pocket, dict) or not all(key in pocket for key in POCKET_KEYS):
            raise ValueError(f"{target_id}: selected receptor-only pocket is incomplete")
        values = [float(pocket[key]) for key in POCKET_KEYS]
        if not all(__import__("math").isfinite(value) for value in values):
            raise ValueError(f"{target_id}: pocket values must be finite")
        if any(values[index] <= 0 for index in (3, 4, 5)):
            raise ValueError(f"{target_id}: pocket dimensions must be positive")

        receptor = confined_file(root, str(target["receptor_pdbqt"]), f"{target_id} receptor")
        ligands_csv = confined_file(root, str(target["ligands_csv"]), f"{target_id} ligand CSV")
        ligand_inputs = load_ligands(ligands_csv, root, target_id)
        if not ligand_inputs:
            raise ValueError(f"{target_id}: no ligand inputs")
        locked = dict(target)
        locked["pocket"] = {key: float(pocket[key]) for key in POCKET_KEYS}
        locked["pocket_metadata"] = {
            "pocket_id": pocket.get("pocket_id"),
            "fpocket_score": pocket.get("fpocket_score"),
            "selection_source": pocket.get("selection_source"),
            "alpha_sphere_count": pocket.get("alpha_sphere_count"),
        }
        locked["receptor_sha256"] = sha(receptor)
        locked["ligands_csv_sha256"] = sha(ligands_csv)
        locked["ligand_inputs"] = ligand_inputs
        locked_targets.append(locked)

    return {
        "phase": "11",
        "status": "LOCKED",
        "parent_phase": "10",
        "dataset_name": template.get("dataset_name"),
        "dataset_root": str(root),
        "engine": template.get("engine", {}),
        "protocol": template.get("protocol", {}),
        "targets": locked_targets,
        "freeze": {
            "template_sha256": sha(template_path.resolve()),
            "pocket_manifest_sha256": sha(pockets_path.resolve()),
            "native_ligand_used_for_pocket_selection": False,
            "labels_used_for_pocket_selection": False,
        },
        "interpretation_policy": {
            "primary_docking_method": "vina_top1",
            "asp_status": "experimental_comparison",
            "no_clinical_or_experimental_affinity_conclusion": True,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--pockets", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    template = json.loads(args.template.read_text(encoding="utf-8"))
    pockets = json.loads(args.pockets.read_text(encoding="utf-8"))
    locked = build_locked_manifest(template, pockets, args.dataset_root, args.template, args.pockets)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(locked, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": "LOCKED", "targets": len(locked["targets"]), "out": str(args.out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
