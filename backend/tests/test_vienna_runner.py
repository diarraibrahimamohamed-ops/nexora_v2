"""Tests for the local ViennaRNA secondary-structure engine."""
import json
import shutil
from pathlib import Path

import pytest

from app.core.rna.vienna_runner import (
    ARTIFACT_FILENAME,
    engine_available,
    engine_available_for_length,
    engine_binary_for_length,
    engine_version,
    normalize_sequence,
    parse_rnafold_report,
    parse_rnalfold_report,
    select_mode,
    build_vienna_secondary_structure,
)

RNAFOLD_OUTPUT = """GGGAAACCCUUUGGGAAACCC
(((...(((...)))...))) ( -5.80)
(((...(((...)))...))) [ -5.91]
(((...(((...)))...))) { -5.80 d=1.08}
 frequency of mfe structure in ensemble 0.831078; ensemble diversity 2.00
"""

RNALFOLD_OUTPUT = """.(((...))) ( -1.20)   36
.(((...(((...)))...))) ( -5.80)   24
.(((...(((...(((...)))...)))...))) (-11.60)   12
(((...(((...(((...(((...)))...)))...)))...))) (-16.20)    1
GGGAAACCCUUUGGGAAACCCUUUGGGAAACCCUUUGGGAAACCC
 (-16.20)
"""


def test_sequence_normalization_and_validation():
    sequence, error = normalize_sequence("acgu acgu\n")
    assert (sequence, error) == ("ACGUACGU", None)

    dna, error = normalize_sequence("ACGTACGT")
    assert (dna, error) == ("ACGUACGU", None)

    shortened, error = normalize_sequence("ACG")
    assert shortened is None and "trop courte" in error

    invalid, error = normalize_sequence("ACGTZ")
    assert invalid is None and "A/C/G/U/T" in error


def test_mode_selection_follows_length_and_can_be_forced():
    assert select_mode(120) == "rnafold"
    assert select_mode(800) == "rnafold"
    assert select_mode(801) == "rnalfold"
    assert select_mode(900, "rnafold") == "rnafold"
    assert select_mode(10, "rnalfold") == "rnalfold"
    # A threshold below the supported minimum cannot force the local mode on short inputs.
    assert select_mode(120, "auto", global_max_nt=10) == "rnalfold"  # threshold is clamped to 60


def test_rnafold_report_parsing_keeps_energy_and_ensemble_terms():
    parsed = parse_rnafold_report(RNAFOLD_OUTPUT)
    assert parsed["sequence"] == "GGGAAACCCUUUGGGAAACCC"
    assert parsed["structure"] == "(((...(((...)))...)))"
    assert parsed["mfe_kcal_per_mol"] == pytest.approx(-5.80)
    assert parsed["ensemble_free_energy_kcal_per_mol"] == pytest.approx(-5.91)
    assert parsed["centroid_structure"] == "(((...(((...)))...)))"
    assert parsed["centroid_distance"] == pytest.approx(1.08)
    assert parsed["mfe_frequency_in_ensemble"] == pytest.approx(0.831078)
    assert parsed["ensemble_diversity"] == pytest.approx(2.00)


def test_rnalfold_report_parsing_keeps_local_structures():
    parsed = parse_rnalfold_report(RNALFOLD_OUTPUT)
    local = parsed["local_structures"]
    assert len(local) == 4
    assert local[0]["start_position"] == 36
    assert local[0]["energy_kcal_per_mol"] == pytest.approx(-1.20)
    assert local[-1]["start_position"] == 1
    assert parsed["sequence"].startswith("GGGAAACCC")
    assert parsed["mfe_kcal_per_mol"] == pytest.approx(-16.20)


def test_unexpected_engine_output_is_reported_not_swallowed():
    with pytest.raises(Exception):
        parse_rnafold_report("")
    with pytest.raises(Exception):
        parse_rnalfold_report("nothing usable here")


def test_rnalfold_empty_report_means_no_local_structure():
    # A valid sequence without any stable local pair yields no structure line.
    parsed = parse_rnalfold_report("")
    assert parsed == {"local_structures": []}


def test_engine_preflight_follows_the_selected_binary():
    # Short inputs need RNAfold, long inputs need RNALfold; a missing binary
    # must be detected for the one the mode will actually run.
    assert engine_binary_for_length(120) == "RNAfold"
    assert engine_binary_for_length(900) == "RNALfold"
    assert engine_available_for_length(120, "/nonexistent/RNAfold", "/nonexistent/RNALfold") is False
    assert engine_available_for_length(900, "/nonexistent/RNAfold", "/nonexistent/RNALfold") is False


def test_engine_version_flag_is_read_from_either_binary_name():
    class Completed:
        def __init__(self, text):
            self.stdout = text
            self.stderr = ""

    import app.core.rna.vienna_runner as runner

    original_run = runner.subprocess.run
    try:
        runner.subprocess.run = lambda *a, **k: Completed("RNALfold 2.5.1\n")
        assert engine_version("RNALfold") == "2.5.1"
        runner.subprocess.run = lambda *a, **k: Completed("RNAfold 2.6.4\n")
        assert engine_version("RNAfold") == "2.6.4"
    finally:
        runner.subprocess.run = original_run


def test_missing_binary_returns_a_clear_error(tmp_path):
    path, error, metadata = build_vienna_secondary_structure(
        "ACGUACGUACGU", str(tmp_path), rnafold_bin="/nonexistent/RNAfold"
    )
    assert path is None
    assert error and "indisponible" in error
    assert metadata == {}


def test_invalid_sequence_is_rejected_before_running_the_engine(tmp_path):
    path, error, metadata = build_vienna_secondary_structure("ACGTZ", str(tmp_path))
    assert path is None
    assert error and "A/C/G/U/T" in error
    assert metadata == {}
    assert not (tmp_path / ARTIFACT_FILENAME).exists()


@pytest.mark.skipif(not engine_available(), reason="ViennaRNA (RNAfold) is not installed")
def test_global_prediction_writes_a_replayable_artifact(tmp_path):
    path, error, metadata = build_vienna_secondary_structure(
        "GGGAAACCCUUUGGGAAACCC", str(tmp_path), mode="rnafold", temperature_c=37.0
    )
    assert error is None
    artifact = json.loads(Path(path).read_text(encoding="utf-8"))

    assert artifact["engine"]["name"] == "ViennaRNA"
    assert artifact["engine"]["network_required"] is False
    assert artifact["engine"]["api_key_required"] is False
    assert artifact["parameters"]["temperature_c"] == pytest.approx(37.0)
    assert artifact["result"]["mfe_kcal_per_mol"] < 0
    assert set(artifact["result"]["structure"]) <= set(".()")
    assert len(artifact["input"]["sequence"]) == artifact["input"]["length"]

    assert metadata["mode"] == "rnafold"
    assert metadata["artifact_format"] == "json"
    assert metadata["network_required"] is False
    assert metadata["interpretation_scope"].startswith("Prédiction thermodynamique")
    assert "Structure MFE" in metadata["preview"]
    assert Path(path).parent == tmp_path


@pytest.mark.skipif(not engine_available(), reason="ViennaRNA (RNAfold) is not installed")
def test_long_sequence_uses_local_folding_window(tmp_path):
    sequence = "GGGAAACCCUUU" * 80  # 960 nt, above the global folding threshold
    path, error, metadata = build_vienna_secondary_structure(sequence, str(tmp_path))
    assert error is None
    artifact = json.loads(Path(path).read_text(encoding="utf-8"))
    assert artifact["engine"]["mode"] == "rnalfold"
    assert artifact["engine"]["version"]
    assert artifact["parameters"]["local_span_nt"] == 150
    assert metadata["local_structure_count"] >= 1
    assert f"Longueur : {len(sequence)} nucléotides" in metadata["preview"]
