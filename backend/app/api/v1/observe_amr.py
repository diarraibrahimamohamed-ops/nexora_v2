"""OBSERVE-AMR clinical cascade capture built on N3XORA ResearchStudy.

This API records pseudonymized observational data only. It does not calculate
causal treatment effects, infer infection in untested episodes, or replace AST.
Patient-level capture is gated by independently reviewed study/site evidence.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.clinical_research import (
    ResearchASTResult,
    ResearchAntimicrobialExposure,
    ResearchCareEvent,
    ResearchClinicalEpisode,
    ResearchDiagnosticTest,
)
from app.models.evidence import ResearchEvidence
from app.models.research import ResearchStudy
from app.models.user import User, UserStatus
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/research", tags=["research-observe-amr"])

_AGE_BANDS = {
    "0_28_days", "29_days_11_months", "1_4_years", "5_14_years",
    "15_17_years", "18_49_years", "50_plus", "unknown",
}
_EVENT_TYPES = {
    "symptom_onset", "first_contact", "formal_consultation", "referral",
    "hospital_admission", "antibiotic_prescribed", "antibiotic_administered",
    "treatment_changed", "transfer", "discharge", "discharge_against_medical_advice", "death", "follow_up",
    "clinical_improved", "clinical_persistent", "clinical_worsened",
    "readmission", "lost_to_follow_up",
}
_CULTURE_TYPES = {"blood_culture", "urine_culture", "other_culture"}
_VALID_AST = {"S", "I", "R", "SDD", "NS"}


def _aware(value: Optional[datetime]):
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        raise ValueError("Les horodatages doivent inclure un fuseau horaire explicite.")
    return value


def _owned_study(db: Session, study_id: int, user: User) -> ResearchStudy:
    study = db.query(ResearchStudy).filter(
        ResearchStudy.id == study_id,
        ResearchStudy.user_id == user.id,
    ).first()
    if study is None:
        raise HTTPException(404, "Étude introuvable.")
    return study


def _require_profile(study: ResearchStudy) -> None:
    profile = (study.metadata_json or {}).get("research_profile") or {}
    if profile.get("id") != "observe_amr_sahel_v1":
        raise HTTPException(
            409,
            detail={
                "message": "Cette route est réservée au profil OBSERVE-AMR.",
                "required_profile": "observe_amr_sahel_v1",
            },
        )


def _require_capture_enabled(study: ResearchStudy) -> None:
    if study.status != "analysis":
        raise HTTPException(
            409,
            detail={
                "message": "La collecte exige une étude soumise puis approuvée indépendamment.",
                "required_study_state": "analysis",
                "current_state": study.status,
            },
        )


def _approved_evidence(
    db: Session,
    study_id: int,
    evidence_kind: str,
    object_id: Optional[str] = None,
) -> bool:
    query = db.query(ResearchEvidence.id).join(
        User,
        ResearchEvidence.reviewed_by == User.id,
    ).filter(
        ResearchEvidence.study_id == study_id,
        ResearchEvidence.object_type == "study",
        ResearchEvidence.evidence_kind == evidence_kind,
        ResearchEvidence.review_status == "accepted",
        ResearchEvidence.reviewed_by.isnot(None),
        ResearchEvidence.created_by != User.id,
        User.is_admin.is_(True),
        User.status == UserStatus.active,
    )
    if object_id is None:
        query = query.filter(ResearchEvidence.object_id.is_(None))
    else:
        query = query.filter(ResearchEvidence.object_id == object_id)
    return query.first() is not None


def _require_site_governance(db: Session, study: ResearchStudy, site_code: str) -> None:
    required = [
        ("ethics_approval", None),
        ("data_protection_plan", None),
        ("approved_clinical_protocol", None),
        ("site_capacity_audit", site_code),
        ("site_authorization", site_code),
    ]
    missing = [
        f"{kind}:{scope or 'study'}"
        for kind, scope in required
        if not _approved_evidence(db, study.id, kind, scope)
    ]
    if missing:
        raise HTTPException(
            409,
            detail={
                "message": (
                    "La saisie de données cliniques est suspendue jusqu'à la revue indépendante "
                    "des pièces de gouvernance et de faisabilité."
                ),
                "missing_approved_evidence": missing,
            },
        )


def _episode(db: Session, study: ResearchStudy, episode_id: int) -> ResearchClinicalEpisode:
    row = db.query(ResearchClinicalEpisode).filter(
        ResearchClinicalEpisode.id == episode_id,
        ResearchClinicalEpisode.study_id == study.id,
    ).first()
    if row is None:
        raise HTTPException(404, "Épisode clinique introuvable.")
    return row


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClinicalEpisodeCreate(_Input):
    site_code: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Z0-9_-]+$")
    subject_key: str = Field(..., min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    episode_key: str = Field(..., min_length=12, max_length=80, pattern=r"^[A-Za-z0-9._:-]+$")
    syndrome_code: str = Field(..., min_length=2, max_length=80)
    syndrome_label: Optional[str] = Field(None, max_length=180)
    age_band: str = Field("unknown", pattern=r"^(0_28_days|29_days_11_months|1_4_years|5_14_years|15_17_years|18_49_years|50_plus|unknown)$")
    sex_category: str = Field("not_recorded", pattern=r"^(female|male|intersex|unknown|not_recorded)$")
    severity_class: str = Field("unknown", pattern=r"^(unknown|low|moderate|high|critical)$")
    eligibility_status: str = Field("eligible", pattern=r"^(eligible|ineligible|pending_review)$")
    eligibility_reason: Optional[str] = Field(None, max_length=1000)
    index_at: datetime
    symptom_onset_at: Optional[datetime] = None
    followup_status: str = Field("pending", pattern=r"^(pending|completed|lost_to_follow_up|withdrawn)$")
    followup_closed_at: Optional[datetime] = None

    @field_validator("subject_key", "episode_key")
    @classmethod
    def key_must_not_look_like_direct_identifier(cls, value):
        if "@" in value or re.search(r"\d{8,}", value) or re.match(r"^\d{4}-\d{2}-\d{2}", value):
            raise ValueError("La clé doit être pseudonymisée et ne peut pas ressembler à un e-mail, téléphone ou date.")
        return value

    @field_validator("index_at", "symptom_onset_at", "followup_closed_at")
    @classmethod
    def explicit_timezone(cls, value):
        return _aware(value)

    @model_validator(mode="after")
    def consistent_episode(self):
        if self.eligibility_status != "eligible" and not (self.eligibility_reason or "").strip():
            raise ValueError("Une raison est obligatoire pour une inclusion en attente ou une exclusion.")
        if self.symptom_onset_at and self.symptom_onset_at > self.index_at:
            raise ValueError("Le début des symptômes ne peut pas être postérieur au temps index.")
        if self.followup_status == "completed" and self.followup_closed_at is None:
            raise ValueError("Un suivi terminé doit avoir un horodatage de clôture.")
        return self


class CareEventCreate(_Input):
    event_type: str = Field(..., min_length=2, max_length=40)
    occurred_at: datetime
    care_level: str = Field("unknown", pattern=r"^(community|primary|district|regional|tertiary|unknown)$")
    source_type: str = Field(..., pattern=r"^(patient_interview|clinical_record|facility_register|study_form|other)$")
    certainty: str = Field("documented", pattern=r"^(documented|patient_reported|estimated|unknown)$")
    source_reference: Optional[str] = Field(None, max_length=255)

    @field_validator("occurred_at")
    @classmethod
    def explicit_timezone(cls, value):
        return _aware(value)

    @field_validator("event_type")
    @classmethod
    def valid_event(cls, value):
        if value not in _EVENT_TYPES:
            raise ValueError("Type d'événement de parcours inconnu.")
        return value


class AntimicrobialExposureCreate(_Input):
    exposure_class: str = Field(..., pattern=r"^(none_reported|confirmed_documented|reported_unverified|unknown)$")
    molecule: Optional[str] = Field(None, max_length=160)
    drug_class: Optional[str] = Field(None, max_length=120)
    indication_reported: Optional[str] = Field(None, max_length=255)
    dose_value: Optional[float] = Field(None, gt=0)
    dose_unit: Optional[str] = Field(None, max_length=40)
    frequency: Optional[str] = Field(None, max_length=80)
    adherence_status: str = Field("unknown", pattern=r"^(adherent|nonadherent|partial|unknown|not_applicable)$")
    source_of_acquisition: str = Field("unknown", pattern=r"^(hospital|pharmacy|informal_vendor|community|leftover|other|unknown)$")
    route: Optional[str] = Field(None, max_length=40)
    reported_start_at: Optional[datetime] = None
    reported_end_at: Optional[datetime] = None
    source_type: str = Field(..., pattern=r"^(patient_interview|prescription|packaging|clinical_record|pharmacy_record|other_document|unknown)$")
    source_reference: Optional[str] = Field(None, max_length=255)
    timing_certainty: str = Field("unknown", pattern=r"^(exact|approximate|unknown)$")

    @field_validator("reported_start_at", "reported_end_at")
    @classmethod
    def explicit_timezone(cls, value):
        return _aware(value)

    @model_validator(mode="after")
    def validate_measurement_class(self):
        details = any([
            self.molecule, self.drug_class, self.indication_reported,
            self.dose_value, self.dose_unit, self.frequency, self.route,
            self.reported_start_at, self.reported_end_at,
        ])
        if (self.dose_value is None) != (self.dose_unit is None):
            raise ValueError("La dose et son unité doivent être fournies ensemble.")
        if self.exposure_class in {"none_reported", "unknown"} and details:
            raise ValueError("Une absence rapportée ou une information inconnue ne doit pas contenir de détails d'exposition.")
        document_sources = {"prescription", "packaging", "clinical_record", "pharmacy_record", "other_document"}
        if self.exposure_class == "confirmed_documented":
            if self.source_type not in document_sources or not (self.source_reference or "").strip():
                raise ValueError("Une exposition confirmée exige une source documentaire et sa référence.")
        if self.exposure_class == "reported_unverified" and self.source_type not in {"patient_interview", "unknown"}:
            raise ValueError("Une exposition non vérifiée doit provenir de l'entretien ou d'une source inconnue.")
        if self.exposure_class == "unknown" and self.source_type != "unknown":
            raise ValueError("Une information inconnue doit être codée avec source_type=unknown.")
        if self.exposure_class == "none_reported" and self.source_type != "patient_interview":
            raise ValueError("Une absence rapportée doit provenir d'un entretien explicite.")
        if self.exposure_class in {"none_reported", "unknown"} and (
            self.adherence_status != "unknown" or self.source_of_acquisition != "unknown"
        ):
            raise ValueError("Les champs d'observance et d'acquisition doivent rester inconnus en l'absence d'exposition renseignée.")
        if self.reported_start_at and self.reported_end_at and self.reported_start_at > self.reported_end_at:
            raise ValueError("La date de début d'exposition dépasse la date de fin.")
        return self


class DiagnosticTestCreate(_Input):
    test_key: str = Field(..., min_length=2, max_length=80, pattern=r"^[A-Za-z0-9._:-]+$")
    test_type: str = Field(..., pattern=r"^(blood_culture|urine_culture|other_culture|molecular_assay|rapid_test|other)$")
    order_status: str = Field(..., pattern=r"^(not_ordered|ordered|cancelled)$")
    decision_reason: Optional[str] = Field(None, pattern=r"^(not_clinically_indicated|clinician_decision|patient_refusal|cost_or_access|no_consumables|laboratory_unavailable|logistics_or_transport|cancelled_after_order|other)$")
    decision_notes: Optional[str] = Field(None, max_length=1000)
    specimen_status: str = Field("not_collected", pattern=r"^(not_collected|collected|received|rejected|processed|not_applicable)$")
    specimen_failure_reason: Optional[str] = Field(None, pattern=r"^(patient_refusal|insufficient_volume|collection_failed|no_consumables|staff_unavailable|transport_unavailable|specimen_rejected|other)$")
    specimen_failure_notes: Optional[str] = Field(None, max_length=1000)
    result_status: str = Field("not_available", pattern=r"^(not_available|negative|positive|contaminated|inconclusive|invalid)$")
    specimen_type: Optional[str] = Field(None, max_length=80)
    specimen_key: Optional[str] = Field(None, max_length=80)
    organism: Optional[str] = Field(None, max_length=180)
    isolate_key: Optional[str] = Field(None, max_length=80)
    ordered_at: Optional[datetime] = None
    collected_at: Optional[datetime] = None
    received_at: Optional[datetime] = None
    result_at: Optional[datetime] = None
    communicated_at: Optional[datetime] = None
    method_name: Optional[str] = Field(None, max_length=160)
    method_version: Optional[str] = Field(None, max_length=80)
    source_type: str = Field("clinical_record", pattern=r"^(clinical_record|laboratory_record|facility_register|study_form|other)$")
    source_reference: Optional[str] = Field(None, max_length=255)

    @field_validator("ordered_at", "collected_at", "received_at", "result_at", "communicated_at")
    @classmethod
    def explicit_timezone(cls, value):
        return _aware(value)

    @model_validator(mode="after")
    def consistent_diagnostic_process(self):
        if self.order_status == "not_ordered":
            if self.decision_reason is None or self.ordered_at is not None or self.specimen_status not in {"not_collected", "not_applicable"} or self.result_status != "not_available":
                raise ValueError("Un test non prescrit exige un motif et ne peut pas avoir d'échantillon ni de résultat.")
        elif self.ordered_at is None:
            raise ValueError("Un test prescrit ou annulé doit conserver l'heure de prescription.")
        if self.order_status == "ordered" and self.decision_reason is not None:
            raise ValueError("Un test prescrit ne peut pas contenir de motif de non-prescription.")
        if self.order_status == "cancelled" and self.decision_reason != "cancelled_after_order":
            raise ValueError("Un test annulé doit porter le motif cancelled_after_order.")
        if self.order_status == "cancelled" and (self.specimen_status not in {"not_collected", "not_applicable"} or self.result_status != "not_available"):
            raise ValueError("Un test annulé ne peut pas avoir d'échantillon exploité ni de résultat.")
        if self.specimen_status == "not_collected" and self.order_status == "ordered" and self.specimen_failure_reason is None:
            raise ValueError("Un prélèvement prescrit mais non collecté exige un motif.")
        if self.specimen_status == "rejected" and self.specimen_failure_reason is None:
            raise ValueError("Un prélèvement rejeté exige un motif.")
        if self.specimen_status not in {"not_collected", "rejected"} and self.specimen_failure_reason is not None:
            raise ValueError("Un motif d'échec de prélèvement est incompatible avec cet état.")
        if self.specimen_status in {"not_collected", "not_applicable"}:
            if self.collected_at or self.received_at or self.specimen_key:
                raise ValueError("Les données de collecte ne sont pas cohérentes avec l'état de l'échantillon.")
        else:
            if not self.specimen_key or self.collected_at is None:
                raise ValueError("Un échantillon collecté exige une clé pseudonymisée et un horodatage.")
        if self.specimen_status in {"received", "rejected", "processed"} and self.received_at is None:
            raise ValueError("La réception de l'échantillon doit être horodatée.")
        if self.result_status == "not_available":
            if self.result_at or self.communicated_at or self.organism or self.isolate_key:
                raise ValueError("Un résultat indisponible ne doit pas être accompagné d'un résultat ou d'une communication.")
        else:
            if self.result_at is None:
                raise ValueError("Un résultat interprété doit être horodaté.")
        if self.result_status in {"negative", "positive", "contaminated", "inconclusive"} and self.specimen_status != "processed":
            raise ValueError("Un résultat interprétable exige un échantillon traité.")
        if self.result_status == "positive" and not (self.organism or "").strip():
            raise ValueError("Un résultat positif doit préciser l'organisme identifié ou détecté.")
        if self.isolate_key and (self.result_status != "positive" or not self.organism):
            raise ValueError("Une clé d'isolat exige un résultat positif et un organisme.")
        ordered_pairs = [
            (self.ordered_at, self.collected_at),
            (self.collected_at, self.received_at),
            (self.received_at, self.result_at),
            (self.result_at, self.communicated_at),
        ]
        if any(left and right and left > right for left, right in ordered_pairs):
            raise ValueError("La chronologie du test comporte des horodatages inversés.")
        return self


class ASTResultCreate(_Input):
    isolate_key: str = Field(..., min_length=2, max_length=80)
    organism: str = Field(..., min_length=2, max_length=180)
    antibiotic_name: str = Field(..., min_length=2, max_length=160)
    interpretation: str = Field(..., pattern=r"^(S|I|R|SDD|NS)$")
    mic_value: Optional[float] = Field(None, gt=0)
    mic_unit: Optional[str] = Field(None, max_length=32)
    method_name: str = Field(..., min_length=2, max_length=120)
    breakpoint_standard: str = Field(..., pattern=r"^(EUCAST|CLSI|OTHER)$")
    breakpoint_version: str = Field(..., min_length=1, max_length=80)

    @model_validator(mode="after")
    def mic_unit_pair(self):
        if (self.mic_value is None) != (self.mic_unit is None):
            raise ValueError("La valeur de CMI et son unité doivent être renseignées ensemble.")
        return self


def _iso(value):
    return value.isoformat() if value is not None else None


def _serialize_episode(row: ResearchClinicalEpisode) -> dict:
    return {
        "id": row.id,
        "study_id": row.study_id,
        "site_code": row.site_code,
        "subject_key": row.subject_key,
        "episode_key": row.episode_key,
        "syndrome_code": row.syndrome_code,
        "syndrome_label": row.syndrome_label,
        "age_band": row.age_band,
        "sex_category": row.sex_category,
        "severity_class": row.severity_class,
        "eligibility_status": row.eligibility_status,
        "eligibility_reason": row.eligibility_reason,
        "index_at": _iso(row.index_at),
        "symptom_onset_at": _iso(row.symptom_onset_at),
        "followup_status": row.followup_status,
        "followup_closed_at": _iso(row.followup_closed_at),
        "created_at": _iso(row.created_at),
    }


def _serialize_event(row: ResearchCareEvent) -> dict:
    return {
        "id": row.id, "event_type": row.event_type, "occurred_at": _iso(row.occurred_at),
        "care_level": row.care_level, "source_type": row.source_type,
        "certainty": row.certainty, "source_reference": row.source_reference,
    }


def _serialize_exposure(row: ResearchAntimicrobialExposure) -> dict:
    return {
        "id": row.id, "exposure_class": row.exposure_class, "molecule": row.molecule,
        "drug_class": row.drug_class, "indication_reported": row.indication_reported,
        "dose_value": float(row.dose_value) if row.dose_value is not None else None,
        "dose_unit": row.dose_unit, "frequency": row.frequency,
        "adherence_status": row.adherence_status, "source_of_acquisition": row.source_of_acquisition,
        "route": row.route,
        "reported_start_at": _iso(row.reported_start_at), "reported_end_at": _iso(row.reported_end_at),
        "source_type": row.source_type, "source_reference": row.source_reference,
        "timing_certainty": row.timing_certainty,
    }


def _serialize_test(row: ResearchDiagnosticTest, ast_rows: list[ResearchASTResult]) -> dict:
    return {
        "id": row.id, "test_key": row.test_key, "test_type": row.test_type,
        "order_status": row.order_status, "decision_reason": row.decision_reason,
        "decision_notes": row.decision_notes, "specimen_status": row.specimen_status,
        "specimen_failure_reason": row.specimen_failure_reason,
        "specimen_failure_notes": row.specimen_failure_notes,
        "result_status": row.result_status, "specimen_type": row.specimen_type,
        "specimen_key": row.specimen_key, "organism": row.organism,
        "isolate_key": row.isolate_key, "ordered_at": _iso(row.ordered_at),
        "collected_at": _iso(row.collected_at), "received_at": _iso(row.received_at),
        "result_at": _iso(row.result_at), "communicated_at": _iso(row.communicated_at),
        "method_name": row.method_name, "method_version": row.method_version,
        "source_type": row.source_type, "source_reference": row.source_reference,
        "ast_results": [{
            "id": ast.id, "isolate_key": ast.isolate_key, "organism": ast.organism,
            "antibiotic_name": ast.antibiotic_name, "interpretation": ast.interpretation,
            "mic_value": float(ast.mic_value) if ast.mic_value is not None else None,
            "mic_unit": ast.mic_unit, "method_name": ast.method_name,
            "breakpoint_standard": ast.breakpoint_standard,
            "breakpoint_version": ast.breakpoint_version,
        } for ast in ast_rows],
    }


def _serialize_full_episode(db: Session, row: ResearchClinicalEpisode) -> dict:
    events = db.query(ResearchCareEvent).filter(
        ResearchCareEvent.episode_id == row.id
    ).order_by(ResearchCareEvent.occurred_at.asc(), ResearchCareEvent.id.asc()).all()
    exposures = db.query(ResearchAntimicrobialExposure).filter(
        ResearchAntimicrobialExposure.episode_id == row.id
    ).order_by(ResearchAntimicrobialExposure.created_at.asc(), ResearchAntimicrobialExposure.id.asc()).all()
    tests = db.query(ResearchDiagnosticTest).filter(
        ResearchDiagnosticTest.episode_id == row.id
    ).order_by(ResearchDiagnosticTest.created_at.asc(), ResearchDiagnosticTest.id.asc()).all()
    test_ids = [test.id for test in tests]
    ast_rows = db.query(ResearchASTResult).filter(
        ResearchASTResult.diagnostic_test_id.in_(test_ids)
    ).order_by(ResearchASTResult.antibiotic_name.asc()).all() if test_ids else []
    ast_by_test = defaultdict(list)
    for ast in ast_rows:
        ast_by_test[ast.diagnostic_test_id].append(ast)
    return {
        "episode": _serialize_episode(row),
        "care_events": [_serialize_event(event) for event in events],
        "antimicrobial_exposures": [_serialize_exposure(exposure) for exposure in exposures],
        "diagnostic_tests": [_serialize_test(test, ast_by_test[test.id]) for test in tests],
    }


@router.post("/studies/{study_id}/clinical-episodes", status_code=201)
def create_clinical_episode(
    study_id: int,
    body: ClinicalEpisodeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    study = _owned_study(db, study_id, current_user)
    _require_profile(study)
    _require_site_governance(db, study, body.site_code)
    _require_capture_enabled(study)
    row = ResearchClinicalEpisode(
        study_id=study.id,
        created_by=current_user.id,
        **body.model_dump(),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Clé d'épisode déjà utilisée dans cette étude, ou contrainte de données non respectée.") from exc
    db.refresh(row)
    return {"success": True, "episode": _serialize_episode(row)}


@router.get("/studies/{study_id}/clinical-episodes")
def list_clinical_episodes(
    study_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    eligibility_status: Optional[str] = Query(None, pattern=r"^(eligible|ineligible|pending_review)$"),
    site_code: Optional[str] = Query(None, min_length=2, max_length=40),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    study = _owned_study(db, study_id, current_user)
    _require_profile(study)
    query = db.query(ResearchClinicalEpisode).filter(ResearchClinicalEpisode.study_id == study.id)
    if eligibility_status:
        query = query.filter(ResearchClinicalEpisode.eligibility_status == eligibility_status)
    if site_code:
        query = query.filter(ResearchClinicalEpisode.site_code == site_code)
    total = query.count()
    rows = query.order_by(ResearchClinicalEpisode.index_at.desc(), ResearchClinicalEpisode.id.desc()).offset(skip).limit(limit).all()
    return {"success": True, "total": total, "episodes": [_serialize_episode(row) for row in rows]}


@router.get("/studies/{study_id}/clinical-episodes/{episode_id}")
def get_clinical_episode(
    study_id: int,
    episode_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    study = _owned_study(db, study_id, current_user)
    _require_profile(study)
    return {"success": True, **_serialize_full_episode(db, _episode(db, study, episode_id))}


@router.post("/studies/{study_id}/clinical-episodes/{episode_id}/care-events", status_code=201)
def add_care_event(
    study_id: int,
    episode_id: int,
    body: CareEventCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    study = _owned_study(db, study_id, current_user)
    _require_profile(study)
    episode = _episode(db, study, episode_id)
    _require_site_governance(db, study, episode.site_code)
    _require_capture_enabled(study)
    row = ResearchCareEvent(episode_id=episode.id, created_by=current_user.id, **body.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "care_event": _serialize_event(row)}


@router.post("/studies/{study_id}/clinical-episodes/{episode_id}/antimicrobial-exposures", status_code=201)
def add_antimicrobial_exposure(
    study_id: int,
    episode_id: int,
    body: AntimicrobialExposureCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    study = _owned_study(db, study_id, current_user)
    _require_profile(study)
    episode = db.query(ResearchClinicalEpisode).filter(
        ResearchClinicalEpisode.id == episode_id,
        ResearchClinicalEpisode.study_id == study.id,
    ).with_for_update().first()
    if episode is None:
        raise HTTPException(404, "Épisode clinique introuvable.")
    _require_site_governance(db, study, episode.site_code)
    _require_capture_enabled(study)
    existing_exposures = db.query(ResearchAntimicrobialExposure).filter(
        ResearchAntimicrobialExposure.episode_id == episode.id
    ).all()
    exclusive_classes = {"none_reported", "unknown"}
    if (
        (body.exposure_class in exclusive_classes and existing_exposures)
        or any(row.exposure_class in exclusive_classes for row in existing_exposures)
    ):
        raise HTTPException(
            409,
            "Une absence rapportée ou une exposition inconnue est exclusive des autres enregistrements A_pre; "
            "les données existantes ne sont pas écrasées.",
        )
    for stamp in (body.reported_start_at, body.reported_end_at):
        if stamp and stamp > episode.index_at:
            raise HTTPException(422, "A_pre ne peut pas contenir une exposition postérieure au temps index hospitalier.")
    row = ResearchAntimicrobialExposure(episode_id=episode.id, created_by=current_user.id, **body.model_dump())
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(422, "Les détails de mesure de l'exposition ne respectent pas les contraintes.") from exc
    db.refresh(row)
    return {"success": True, "antimicrobial_exposure": _serialize_exposure(row)}


@router.post("/studies/{study_id}/clinical-episodes/{episode_id}/diagnostic-tests", status_code=201)
def add_diagnostic_test(
    study_id: int,
    episode_id: int,
    body: DiagnosticTestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    study = _owned_study(db, study_id, current_user)
    _require_profile(study)
    episode = _episode(db, study, episode_id)
    _require_site_governance(db, study, episode.site_code)
    _require_capture_enabled(study)
    row = ResearchDiagnosticTest(episode_id=episode.id, created_by=current_user.id, **body.model_dump())
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Clé de test déjà utilisée, ou état diagnostique incompatible avec les contraintes.") from exc
    db.refresh(row)
    return {"success": True, "diagnostic_test": _serialize_test(row, [])}


@router.post(
    "/studies/{study_id}/clinical-episodes/{episode_id}/diagnostic-tests/{test_id}/ast-results",
    status_code=201,
)
def add_ast_result(
    study_id: int,
    episode_id: int,
    test_id: int,
    body: ASTResultCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    study = _owned_study(db, study_id, current_user)
    _require_profile(study)
    episode = _episode(db, study, episode_id)
    _require_site_governance(db, study, episode.site_code)
    _require_capture_enabled(study)
    test = db.query(ResearchDiagnosticTest).filter(
        ResearchDiagnosticTest.id == test_id,
        ResearchDiagnosticTest.episode_id == episode.id,
    ).first()
    if test is None:
        raise HTTPException(404, "Test diagnostique introuvable.")
    if test.result_status != "positive" or not test.isolate_key:
        raise HTTPException(409, "Un AST doit être rattaché à un résultat positif disposant d'une clé d'isolat.")
    if body.isolate_key != test.isolate_key or body.organism != test.organism:
        raise HTTPException(422, "L'AST doit reprendre exactement l'isolat et l'organisme du test source.")
    row = ResearchASTResult(
        diagnostic_test_id=test.id,
        created_by=current_user.id,
        **body.model_dump(),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "AST déjà enregistré pour cet antibiotique et cette version de breakpoint.") from exc
    db.refresh(row)
    return {"success": True, "ast_result": {
        "id": row.id, "diagnostic_test_id": row.diagnostic_test_id,
        "isolate_key": row.isolate_key, "organism": row.organism,
        "antibiotic_name": row.antibiotic_name, "interpretation": row.interpretation,
        "mic_value": float(row.mic_value) if row.mic_value is not None else None,
        "mic_unit": row.mic_unit, "method_name": row.method_name,
        "breakpoint_standard": row.breakpoint_standard,
        "breakpoint_version": row.breakpoint_version,
    }}


def _wilson_interval(successes: int, total: int, z: float = 1.959963984540054):
    """Wilson score interval for a binomial proportion; return None without a denominator."""
    if total <= 0:
        return None
    p = successes / total
    z2 = z * z
    denominator = 1 + z2 / total
    centre = (p + z2 / (2 * total)) / denominator
    radius = z * ((p * (1 - p) / total + z2 / (4 * total * total)) ** 0.5) / denominator
    return [max(0.0, centre - radius), min(1.0, centre + radius)]


@router.get("/studies/{study_id}/observe-amr/summary")
def observe_amr_summary(
    study_id: int,
    site_code: Optional[str] = Query(None, min_length=2, max_length=40),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    study = _owned_study(db, study_id, current_user)
    _require_profile(study)

    episodes = db.query(ResearchClinicalEpisode).filter(
        ResearchClinicalEpisode.study_id == study.id
    )
    if site_code:
        episodes = episodes.filter(ResearchClinicalEpisode.site_code == site_code)
    eligible_episode_rows = episodes.filter(
        ResearchClinicalEpisode.eligibility_status == "eligible"
    ).order_by(ResearchClinicalEpisode.id.asc()).all()
    eligible_count = len(eligible_episode_rows)
    episode_by_id = {episode.id: episode for episode in eligible_episode_rows}
    base_episode_ids = db.query(ResearchClinicalEpisode.id).filter(
        ResearchClinicalEpisode.study_id == study.id,
        ResearchClinicalEpisode.eligibility_status == "eligible",
    )
    if site_code:
        base_episode_ids = base_episode_ids.filter(ResearchClinicalEpisode.site_code == site_code)
    eligible_ids = base_episode_ids.subquery()

    decision_episodes = db.query(func.count(func.distinct(ResearchDiagnosticTest.episode_id))).join(
        eligible_ids, ResearchDiagnosticTest.episode_id == eligible_ids.c.id
    ).scalar() or 0
    sampled_episode_ids = {
        episode_id
        for (episode_id,) in db.query(
            func.distinct(ResearchDiagnosticTest.episode_id)
        ).join(
            eligible_ids, ResearchDiagnosticTest.episode_id == eligible_ids.c.id
        ).filter(
            ResearchDiagnosticTest.specimen_status.in_(["collected", "received", "rejected", "processed"])
        ).all()
    }
    specimen_episodes = len(sampled_episode_ids)

    tests_query = db.query(ResearchDiagnosticTest).join(
        eligible_ids, ResearchDiagnosticTest.episode_id == eligible_ids.c.id
    )
    if site_code:
        tests_query = tests_query.join(
            ResearchClinicalEpisode,
            ResearchClinicalEpisode.id == ResearchDiagnosticTest.episode_id,
        ).filter(ResearchClinicalEpisode.site_code == site_code)
    test_rows = tests_query.all()

    culture_rows = [
        row for row in test_rows
        if row.test_type in _CULTURE_TYPES
        and row.specimen_status == "processed"
        and row.result_status in {"positive", "negative"}
    ]
    culture_positive = sum(row.result_status == "positive" for row in culture_rows)

    # Descriptive comparison requested in the protocol: preserve measured strata,
    # but do not interpret these crude differences as causal effects.
    tested_vs_not_tested = {}
    for label, group_episodes in (
        ("with_specimen", [e for e in eligible_episode_rows if e.id in sampled_episode_ids]),
        ("without_specimen", [e for e in eligible_episode_rows if e.id not in sampled_episode_ids]),
    ):
        tested_vs_not_tested[label] = {
            "n_episodes": len(group_episodes),
            "age_band": {
                value: sum(e.age_band == value for e in group_episodes)
                for value in sorted({e.age_band for e in group_episodes})
            },
            "sex_category": {
                value: sum(e.sex_category == value for e in group_episodes)
                for value in sorted({e.sex_category for e in group_episodes})
            },
            "severity_class": {
                value: sum(e.severity_class == value for e in group_episodes)
                for value in sorted({e.severity_class for e in group_episodes})
            },
            "syndrome": {
                value: sum(e.syndrome_code == value for e in group_episodes)
                for value in sorted({e.syndrome_code for e in group_episodes})
            },
        }

    syndrome_summary = {}
    for episode in eligible_episode_rows:
        group = syndrome_summary.setdefault(episode.syndrome_code, {
            "n_eligible": 0, "n_with_specimen": 0,
            "interpretable_cultures": 0, "positive_cultures": 0,
        })
        group["n_eligible"] += 1
        if episode.id in sampled_episode_ids:
            group["n_with_specimen"] += 1
    for test in test_rows:
        episode = episode_by_id.get(test.episode_id)
        if (
            episode is not None
            and test.test_type in _CULTURE_TYPES
            and test.specimen_status == "processed"
            and test.result_status in {"positive", "negative"}
        ):
            group = syndrome_summary[episode.syndrome_code]
            group["interpretable_cultures"] += 1
            group["positive_cultures"] += int(test.result_status == "positive")
    for group in syndrome_summary.values():
        n_cultures = group["interpretable_cultures"]
        group["diagnostic_coverage"] = (
            group["n_with_specimen"] / group["n_eligible"] if group["n_eligible"] else None
        )
        group["diagnostic_coverage_wilson_95_ci"] = _wilson_interval(
            group["n_with_specimen"], group["n_eligible"]
        )
        group["culture_positivity"] = (
            group["positive_cultures"] / n_cultures if n_cultures else None
        )
        group["culture_positivity_wilson_95_ci"] = _wilson_interval(
            group["positive_cultures"], n_cultures
        )

    clinical_event_types = (
        "clinical_improved", "clinical_persistent", "clinical_worsened",
        "transfer", "discharge", "discharge_against_medical_advice",
        "death", "lost_to_follow_up", "readmission",
    )
    clinical_outcomes = {}
    for event_type in clinical_event_types:
        outcome_query = db.query(
            func.count(func.distinct(ResearchCareEvent.episode_id))
        ).join(
            eligible_ids, ResearchCareEvent.episode_id == eligible_ids.c.id
        ).filter(ResearchCareEvent.event_type == event_type)
        clinical_outcomes[event_type] = outcome_query.scalar() or 0

    ast_query = db.query(ResearchASTResult).join(
        ResearchDiagnosticTest,
        ResearchASTResult.diagnostic_test_id == ResearchDiagnosticTest.id,
    ).join(
        eligible_ids,
        ResearchDiagnosticTest.episode_id == eligible_ids.c.id,
    )
    if site_code:
        ast_query = ast_query.join(
            ResearchClinicalEpisode,
            ResearchClinicalEpisode.id == ResearchDiagnosticTest.episode_id,
        ).filter(ResearchClinicalEpisode.site_code == site_code)
    ast_rows = ast_query.all()
    ast_groups = {}
    for row in ast_rows:
        key = (row.organism, row.antibiotic_name, row.breakpoint_standard, row.breakpoint_version)
        counts = ast_groups.setdefault(key, {"S": 0, "I": 0, "R": 0, "SDD": 0, "NS": 0})
        if row.interpretation in _VALID_AST:
            counts[row.interpretation] += 1
    ast_summary = []
    for (organism, antibiotic, standard, version), counts in sorted(ast_groups.items()):
        denominator = sum(counts.values())
        ast_summary.append({
            "organism": organism,
            "antibiotic": antibiotic,
            "breakpoint_standard": standard,
            "breakpoint_version": version,
            "n_valid_ast": denominator,
            "interpretations": counts,
            "resistant_fraction_R_only": counts["R"] / denominator if denominator else None,
            "resistant_fraction_R_only_wilson_95_ci": _wilson_interval(counts["R"], denominator),
            "small_sample_warning": (
                "Effectif AST inférieur à 30; interprétation très imprécise."
                if denominator < 30 else None
            ),
            "note": "I, SDD et NS restent des catégories distinctes; elles ne sont pas fusionnées avec R.",
        })

    exposure_query = db.query(
        ResearchAntimicrobialExposure.exposure_class,
        func.count(ResearchAntimicrobialExposure.id),
    ).join(
        ResearchClinicalEpisode,
        ResearchAntimicrobialExposure.episode_id == ResearchClinicalEpisode.id,
    ).filter(
        ResearchClinicalEpisode.study_id == study.id,
        ResearchClinicalEpisode.eligibility_status == "eligible",
    )
    if site_code:
        exposure_query = exposure_query.filter(ResearchClinicalEpisode.site_code == site_code)
    exposure_summary = {kind: count for kind, count in exposure_query.group_by(
        ResearchAntimicrobialExposure.exposure_class
    ).all()}

    return {
        "success": True,
        "scope": {
            "study_id": study.id,
            "site_code": site_code,
            "eligible_episodes": eligible_count,
            "tested_episodes_with_specimen": specimen_episodes,
            "diagnostic_coverage": specimen_episodes / eligible_count if eligible_count else None,
            "diagnostic_coverage_wilson_95_ci": _wilson_interval(specimen_episodes, eligible_count),
            "episodes_with_any_diagnostic_decision_record": decision_episodes,
            "eligible_episodes_without_diagnostic_decision_record": max(0, eligible_count - decision_episodes),
        },
        "diagnostic_process": {
            "test_records": len(test_rows),
            "not_ordered_records": sum(row.order_status == "not_ordered" for row in test_rows),
            "cancelled_records": sum(row.order_status == "cancelled" for row in test_rows),
            "ordered_but_not_collected_records": sum(
                row.order_status == "ordered" and row.specimen_status == "not_collected"
                for row in test_rows
            ),
            "non_ordered_by_reason": {
                reason: sum(row.order_status == "not_ordered" and row.decision_reason == reason for row in test_rows)
                for reason in sorted({row.decision_reason for row in test_rows if row.order_status == "not_ordered"})
            },
            "specimen_failure_by_reason": {
                reason: sum(row.specimen_failure_reason == reason for row in test_rows)
                for reason in sorted({row.specimen_failure_reason for row in test_rows if row.specimen_failure_reason})
            },
            "rejected_specimens": sum(row.specimen_status == "rejected" for row in test_rows),
            "processed_cultures_with_interpretable_result": len(culture_rows),
            "positive_cultures": culture_positive,
            "culture_positivity_among_interpretable_cultures": (
                culture_positive / len(culture_rows) if culture_rows else None
            ),
            "culture_positivity_wilson_95_ci": _wilson_interval(culture_positive, len(culture_rows)),
            "positivity_denominator_excludes": ["not tested", "not collected", "rejected", "contaminated", "invalid", "inconclusive"],
        },
        "pre_admission_antibiotic_exposure": exposure_summary,
        "tested_vs_not_tested_characteristics": tested_vs_not_tested,
        "by_syndrome": syndrome_summary,
        "clinical_outcome_event_counts": clinical_outcomes,
        "ast_by_organism_antibiotic_and_breakpoint": ast_summary,
        "interpretation_limits": [
            "Les dénominateurs portent uniquement sur les épisodes éligibles enregistrés dans cette étude et ce site.",
            "Une culture positive parmi les cultures interprétables n'est pas une prévalence dans la population générale.",
            "Les épisodes sans décision diagnostique enregistrée ne sont pas reclassés comme non testés.",
            "Une exposition rapportée sans document n'est pas assimilée à une exposition confirmée.",
            "Les catégories d'AST restent liées au standard et à sa version déclarés.",
            "Les proportions sont brutes; les intervalles de Wilson ne corrigent ni la sélection diagnostique ni les facteurs de confusion.",
            "Les épisodes testés et non testés sont décrits par variables enregistrées, sans imputation d'un résultat microbiologique aux non-testés.",
            "Ce résumé descriptif ne produit ni estimation nationale, ni effet causal d'une stratégie thérapeutique.",
        ],
    }
