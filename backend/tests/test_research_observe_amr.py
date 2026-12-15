"""OBSERVE-AMR: pseudonymization, governance, denominators and AST guards."""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.evidence import ResearchEvidence
from app.models.research import ResearchStudy
from app.models.user import User
from app.services.research_profiles import get_profile


def _token(client, username, email):
    client.post("/api/v1/auth/register", json={
        "username": username, "email": email, "password": "password123"
    })
    response = client.post("/api/v1/auth/token", data={
        "username": email, "password": "password123"
    }, headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _study(client, headers):
    response = client.post("/api/v1/research/studies", headers=headers, json={
        "name": "OBSERVE-AMR pilot",
        "disease": "bacterial_infection",
        "pathogen": "Bacteria — syndrome-specific",
        "country_focus": "Mali",
        "region_scope": "Sahel",
        "objective": "Documenter la cascade diagnostique et les dénominateurs.",
        "hypothesis": "La sélection des tests varie selon le parcours de soins et les capacités locales.",
        "profile_id": "observe_amr_sahel_v1",
    })
    assert response.status_code == 200, response.text
    return response.json()["study"]["id"]


def _accept_governance(db, study_id, owner, reviewer, site_code="SITE_A"):
    required = [
        ("ethics_approval", None),
        ("data_protection_plan", None),
        ("approved_clinical_protocol", None),
        ("site_capacity_audit", site_code),
        ("site_authorization", site_code),
    ]
    for kind, object_id in required:
        db.add(ResearchEvidence(
            study_id=study_id,
            object_type="study",
            object_id=object_id,
            evidence_kind=kind,
            evidence_status="observation",
            evidence_grade="C",
            claim=f"Document de gouvernance vérifié indépendamment: {kind}.",
            source_type="institutional_document",
            source_id=f"TEST-{kind}-{object_id or 'STUDY'}",
            method="document_review",
            tool_name="N3XORA independent governance review",
            created_by=owner.id,
            review_status="accepted",
            reviewed_by=reviewer.id,
            reviewed_at=datetime.utcnow(),
            review_reason="Pièce de test vérifiée par un relecteur indépendant.",
        ))
    db.commit()


def _episode_payload(subject, episode, now, **overrides):
    payload = {
        "site_code": "SITE_A",
        "subject_key": subject,
        "episode_key": episode,
        "syndrome_code": "BSI_SUSPECTED",
        "syndrome_label": "Suspicion d'infection sanguine",
        "age_band": "18_49_years",
        "severity_class": "high",
        "eligibility_status": "eligible",
        "index_at": now.isoformat(),
        "symptom_onset_at": (now - timedelta(days=2)).isoformat(),
    }
    payload.update(overrides)
    return payload


def test_observe_amr_profile_is_versioned_and_pilot_gated():
    profile = get_profile("observe_amr_sahel_v1")
    assert profile["version"] == "1.0.0"
    assert profile["status"] == "pilot_requires_governance_and_site_validation"
    assert "diagnostic_decision_and_specimen_process_capture" in profile["workflow"]
    assert any("No national prevalence estimate" in item for item in profile["constraints"])


def test_patient_level_capture_is_blocked_without_independent_governance(client, db):
    owner_token = _token(client, "observe_blocked", "observe-blocked@nexora.test")
    headers = {"Authorization": f"Bearer {owner_token}"}
    study_id = _study(client, headers)
    now = datetime.now(timezone.utc)
    blocked = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes",
        headers=headers,
        json=_episode_payload("ABCDEFGHIJKLMNOP", "QRSTUVWXYZ234567", now),
    )
    assert blocked.status_code == 409
    missing = blocked.json()["detail"]["missing_approved_evidence"]
    assert "ethics_approval:study" in missing
    assert "site_capacity_audit:SITE_A" in missing
    assert "approved_clinical_protocol:study" in missing
    assert db.query(ResearchStudy).filter_by(id=study_id).one().status == "draft"


def test_observe_amr_cascade_and_summaries_keep_distinct_denominators(client, db):
    owner_token = _token(client, "observe_owner", "observe-owner@nexora.test")
    headers = {"Authorization": f"Bearer {owner_token}"}
    study_id = _study(client, headers)
    owner = db.query(User).filter_by(email="observe-owner@nexora.test").one()

    reviewer_token = _token(client, "observe_reviewer", "observe-reviewer@nexora.test")
    reviewer = db.query(User).filter_by(email="observe-reviewer@nexora.test").one()
    reviewer.is_admin = True
    db.commit()
    _accept_governance(db, study_id, owner, reviewer)

    submitted = client.post(
        f"/api/v1/research/studies/{study_id}/workflow/transitions",
        headers=headers,
        json={"action": "submit_for_review"},
    )
    assert submitted.status_code == 200, submitted.text
    reviewed = client.post(
        f"/api/v1/research/studies/{study_id}/workflow/review-data",
        headers={"Authorization": f"Bearer {reviewer_token}"},
        json={"reason": "Protocole, éthique, protection des données et capacités du site vérifiés."},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["state"] == "analysis"

    now = datetime.now(timezone.utc)
    created = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes",
        headers=headers,
        json=_episode_payload("ABCDEFGHIJKLMNOP", "QRSTUVWXYZ234567", now),
    )
    assert created.status_code == 201, created.text
    episode_id = created.json()["episode"]["id"]

    event = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes/{episode_id}/care-events",
        headers=headers,
        json={
            "event_type": "first_contact",
            "occurred_at": (now - timedelta(days=1)).isoformat(),
            "care_level": "primary",
            "source_type": "patient_interview",
            "certainty": "patient_reported",
            "source_reference": "INTERVIEW01",
        },
    )
    assert event.status_code == 201, event.text

    unknown = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes/{episode_id}/antimicrobial-exposures",
        headers=headers,
        json={"exposure_class": "unknown", "source_type": "unknown"},
    )
    assert unknown.status_code == 201, unknown.text
    contradictory = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes/{episode_id}/antimicrobial-exposures",
        headers=headers,
        json={"exposure_class": "none_reported", "source_type": "patient_interview"},
    )
    assert contradictory.status_code == 409

    collected = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes/{episode_id}/diagnostic-tests",
        headers=headers,
        json={
            "test_key": "BC01",
            "test_type": "blood_culture",
            "order_status": "ordered",
            "specimen_status": "processed",
            "result_status": "positive",
            "specimen_type": "blood",
            "specimen_key": "ABCDEFGHJKLMNPQRSTUVWXYZ",
            "organism": "Escherichia coli",
            "isolate_key": "BCDEFGHJKLMNPQRSTUVWXYZ2",
            "ordered_at": (now - timedelta(hours=6)).isoformat(),
            "collected_at": (now - timedelta(hours=5)).isoformat(),
            "received_at": (now - timedelta(hours=4)).isoformat(),
            "result_at": (now - timedelta(hours=1)).isoformat(),
            "communicated_at": now.isoformat(),
            "method_name": "Blood culture",
            "method_version": "SOP-1",
            "source_type": "laboratory_record",
        },
    )
    assert collected.status_code == 201, collected.text
    test_id = collected.json()["diagnostic_test"]["id"]

    ast = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes/{episode_id}/diagnostic-tests/{test_id}/ast-results",
        headers=headers,
        json={
            "isolate_key": "BCDEFGHJKLMNPQRSTUVWXYZ2",
            "organism": "Escherichia coli",
            "antibiotic_name": "Ceftriaxone",
            "interpretation": "R",
            "mic_value": 8.0,
            "mic_unit": "mg/L",
            "method_name": "Broth microdilution",
            "breakpoint_standard": "EUCAST",
            "breakpoint_version": "2026",
        },
    )
    assert ast.status_code == 201, ast.text

    no_test = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes",
        headers=headers,
        json=_episode_payload("BCDEFGHJKLMNPQRST", "STUVWXYZ2A4B6C8D", now - timedelta(hours=3)),
    )
    assert no_test.status_code == 201, no_test.text
    no_test_id = no_test.json()["episode"]["id"]
    not_ordered = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes/{no_test_id}/diagnostic-tests",
        headers=headers,
        json={
            "test_key": "BC_NOT_ORDERED",
            "test_type": "blood_culture",
            "order_status": "not_ordered",
            "decision_reason": "no_consumables",
            "specimen_status": "not_collected",
            "result_status": "not_available",
            "source_type": "clinical_record",
        },
    )
    assert not_ordered.status_code == 201, not_ordered.text

    third = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes",
        headers=headers,
        json=_episode_payload("CDEFGHJKLMNPQRS2", "TUVWXYZ2A4B6C8D9", now - timedelta(hours=2)),
    )
    assert third.status_code == 201, third.text

    summary = client.get(
        f"/api/v1/research/studies/{study_id}/observe-amr/summary",
        headers=headers,
    )
    assert summary.status_code == 200, summary.text
    payload = summary.json()
    assert payload["scope"]["eligible_episodes"] == 3
    assert payload["scope"]["tested_episodes_with_specimen"] == 1
    assert payload["scope"]["diagnostic_coverage"] == pytest.approx(1 / 3)
    assert payload["scope"]["episodes_with_any_diagnostic_decision_record"] == 2
    assert payload["scope"]["eligible_episodes_without_diagnostic_decision_record"] == 1
    assert payload["diagnostic_process"]["processed_cultures_with_interpretable_result"] == 1
    assert payload["diagnostic_process"]["positive_cultures"] == 1
    assert payload["diagnostic_process"]["culture_positivity_among_interpretable_cultures"] == 1.0
    ast_summary = payload["ast_by_organism_antibiotic_and_breakpoint"][0]
    assert ast_summary["n_valid_ast"] == 1
    assert ast_summary["resistant_fraction_R_only"] == 1.0
    assert any("exposition" in item.lower() for item in payload["interpretation_limits"])


def test_episode_rejects_subject_keys_that_look_like_direct_identifiers(client):
    owner_token = _token(client, "observe_id_guard", "observe-id-guard@nexora.test")
    headers = {"Authorization": f"Bearer {owner_token}"}
    study_id = _study(client, headers)
    now = datetime.now(timezone.utc)
    response = client.post(
        f"/api/v1/research/studies/{study_id}/clinical-episodes",
        headers=headers,
        json=_episode_payload("patient-123456789", "episode-123456", now),
    )
    assert response.status_code == 422
