from app.main import app
from app.core.rna.vienna_runner import (
    build_vienna_secondary_structure,
    engine_available,
    normalize_sequence,
)
from app.models.rna_structure_job import RnaStructureJob
from app.workers.rna_structure_tasks import predict_rna_secondary_structure_task


def test_rna_structure_routes_registered():
    paths={route.path for route in app.routes}
    assert "/api/v1/rna-structure/submit" in paths
    assert "/api/v1/rna-structure/{job_id}" in paths
    assert "/api/v1/rna-structure/{job_id}/artifact" in paths


def test_rna_structure_model_columns():
    assert RnaStructureJob.__tablename__=="rna_structure_jobs"
    assert {"user_id","sequence","status","metadata_json","artifact_path"}.issubset(set(RnaStructureJob.__table__.columns.keys()))


def test_rna_celery_task_registered():
    assert predict_rna_secondary_structure_task.name=="rna_structure.predict_secondary"


def test_rna_submit_uses_the_local_engine_not_a_remote_key():
    from app.api.v1 import rna_structure as rna_api
    source = open(rna_api.__file__, encoding="utf-8").read()
    assert "TAMARIND" not in source
    assert "engine_available" in source


def test_rna_sequence_normalization_accepts_dna_input():
    sequence, error = normalize_sequence("ACGTACGT")
    assert error is None
    assert sequence == "ACGUACGU"


def test_rna_invalid_sequence_rejected_before_running_the_engine(tmp_path):
    path, error, metadata = build_vienna_secondary_structure("ACGTZ", str(tmp_path))
    assert path is None
    assert error and "bases A/C/G/U/T" in error
    assert metadata == {}


def test_rna_local_engine_is_declared_offline():
    if not engine_available():
        # The binary is installed in the backend image; a developer machine without
        # ViennaRNA still reports the missing engine instead of silently calling a remote API.
        path, error, metadata = build_vienna_secondary_structure("ACGUACGU", "/tmp/nexora-rna-check")
        assert path is None
        assert "indisponible" in error
        assert metadata == {}
        return
    path, error, metadata = build_vienna_secondary_structure("ACGUACGU", "/tmp/nexora-rna-check")
    assert error is None
    assert metadata["network_required"] is False
    assert metadata["api_key_required"] is False
