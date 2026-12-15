"""API endpoints for the research-study FSM and audit timeline."""
from __future__ import annotations

import hashlib

from typing import Optional
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.docking import DockingJob, JobStatus
from app.models.evidence import ResearchEvidence
from app.models.clinical_research import ResearchClinicalEpisode
from app.models.research import (
    ResearchDockingComparison, ResearchDockingRun, ResearchStudy,
    ResearchStructureComparison, ResearchTarget, ResearchVariant,
)
from app.models.user import User, UserStatus
from app.models.virtual_screening import ResearchScreeningCompound, ResearchScreeningRun
from app.models.workflow import ResearchWorkflowEvent
from app.services.auth_service import get_current_user
from app.services.research_workflow_fsm import (
    ACTION_DESCRIPTIONS, allowed_actions, resolve_transition,
)
from app.services.research_workflow_hfsm import (
    ensure_research_lifecycle_run,
    serialize_research_lifecycle_run,
    transition_research_lifecycle,
)
from app.services.scientific_workflow_engine import WorkflowConflict

router = APIRouter(prefix="/research", tags=["research workflow"])


def _owned_study(db: Session, study_id: int, user: User, *, lock: bool = False) -> ResearchStudy:
    query = db.query(ResearchStudy).filter(
        ResearchStudy.id == study_id,
        ResearchStudy.user_id == user.id,
    )
    if lock:
        query = query.with_for_update()
    study = query.first()
    if study is None:
        raise HTTPException(status_code=404, detail="Étude introuvable.")
    return study


def _active_independent_reviewer(db: Session, study_id: int, user: User, *, lock: bool = False) -> ResearchStudy:
    user_status = user.status.value if hasattr(user.status, "value") else str(user.status)
    if not user.is_admin or user_status != UserStatus.active.value:
        raise HTTPException(status_code=403, detail="Un administrateur actif est requis pour cette revue.")
    query = db.query(ResearchStudy).filter(ResearchStudy.id == study_id)
    if lock:
        query = query.with_for_update()
    study = query.first()
    if study is None:
        raise HTTPException(status_code=404, detail="Étude introuvable.")
    if study.user_id == user.id:
        raise HTTPException(status_code=403, detail="L'auteur d'une étude ne peut pas approuver sa propre étude.")
    return study


def _review_transition(
    study_id: int,
    action: str,
    reason: str,
    db: Session,
    reviewer: User,
    idempotency_key: Optional[str],
) -> dict:
    study = _active_independent_reviewer(db, study_id, reviewer, lock=True)
    try:
        lifecycle_run, _ = ensure_research_lifecycle_run(db, study)
    except WorkflowConflict as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    supplied_key = (idempotency_key or "").strip() or None
    if idempotency_key is not None and (not supplied_key or len(supplied_key) > 128):
        raise HTTPException(status_code=422, detail="Idempotency-Key doit contenir 1 à 128 caractères.")
    key = (
        f"review:{action}:{hashlib.sha256(supplied_key.encode('utf-8')).hexdigest()}"
        if supplied_key else None
    )
    if key:
        existing = db.query(ResearchWorkflowEvent).filter(
            ResearchWorkflowEvent.study_id == study_id,
            ResearchWorkflowEvent.idempotency_key == key,
        ).first()
        if existing:
            if (
                existing.actor_id == reviewer.id
                and existing.action == action
                and existing.reason == reason.strip()
            ):
                return {
                    "success": True,
                    "idempotent_replay": True,
                    "state": study.status,
                    "event": _serialize_event(existing),
                    "scientific_workflow": serialize_research_lifecycle_run(lifecycle_run),
                }
            raise HTTPException(status_code=409, detail="Cette clé d'idempotence est déjà liée à une autre décision de revue.")
    current_state = study.status or "draft"
    decision = resolve_transition(current_state, action, resume_state=(study.metadata_json or {}).get("workflow_resume_state"))
    if not decision.allowed:
        raise HTTPException(status_code=409, detail=decision.reason)
    if not (reason or "").strip():
        raise HTTPException(status_code=422, detail="Une justification de revue est obligatoire.")
    blockers = _readiness(db, study, action)
    if blockers:
        raise HTTPException(status_code=409, detail={"message": "Préconditions scientifiques non satisfaites.", "blockers": blockers})

    try:
        lifecycle_run = transition_research_lifecycle(
            db, study, action=action, expected_to_state=decision.to_state,
            actor_user_id=reviewer.id, reason=reason.strip(), idempotency_key=key,
        )
    except WorkflowConflict as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    study.status = decision.to_state
    study.updated_at = datetime.utcnow()
    event = ResearchWorkflowEvent(
        study_id=study_id,
        actor_id=reviewer.id,
        from_state=current_state,
        to_state=decision.to_state,
        action=action,
        reason=reason.strip(),
        payload={
            "description": ACTION_DESCRIPTIONS[action],
            "readiness": _result_counts(db, study_id),
            "policy_version": "research-study-fsm-v2-independent-review",
            "reviewer_is_active_admin": True,
            "independent_of_study_owner": True,
        },
        idempotency_key=key,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return {
        "success": True,
        "idempotent_replay": False,
        "state": study.status,
        "allowed_actions": allowed_actions(study.status),
        "event": _serialize_event(event),
        "scientific_workflow": serialize_research_lifecycle_run(lifecycle_run),
    }


def _result_counts(db: Session, study_id: int) -> dict:
    completed_runs = (
        db.query(ResearchDockingRun)
        .join(DockingJob, ResearchDockingRun.docking_job_id == DockingJob.id)
        .filter(ResearchDockingRun.study_id == study_id, DockingJob.status == JobStatus.completed)
        .count()
    )
    completed_compounds = (
        db.query(ResearchScreeningCompound)
        .join(ResearchScreeningRun, ResearchScreeningCompound.screening_id == ResearchScreeningRun.id)
        .join(DockingJob, ResearchScreeningCompound.docking_job_id == DockingJob.id)
        .filter(
            ResearchScreeningRun.study_id == study_id,
            DockingJob.status == JobStatus.completed,
        ).count()
    )
    structure_comparisons = db.query(ResearchStructureComparison).filter(
        ResearchStructureComparison.study_id == study_id,
        ResearchStructureComparison.status == "computed",
    ).count()
    docking_comparisons = db.query(ResearchDockingComparison).filter(
        ResearchDockingComparison.study_id == study_id,
        ResearchDockingComparison.status == "computed",
    ).count()
    evidence = db.query(ResearchEvidence).filter(
        ResearchEvidence.study_id == study_id
    ).count()
    return {
        "completed_docking_runs": completed_runs,
        "completed_screening_compounds": completed_compounds,
        "structure_comparisons": structure_comparisons,
        "docking_comparisons": docking_comparisons,
        "evidence_records": evidence,
        "computational_outputs": completed_runs + structure_comparisons + docking_comparisons,
    }


def _is_observe_amr_study(study: ResearchStudy) -> bool:
    profile = (study.metadata_json or {}).get("research_profile") or {}
    return profile.get("id") == "observe_amr_sahel_v1"


def _observe_amr_accepted_evidence(db: Session, study_id: int, evidence_kind: str):
    return db.query(ResearchEvidence).join(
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


def _observe_amr_sites_with_accepted_evidence(db: Session, study_id: int, evidence_kind: str) -> set[str]:
    rows = _observe_amr_accepted_evidence(db, study_id, evidence_kind).with_entities(
        ResearchEvidence.object_id
    ).filter(ResearchEvidence.object_id.isnot(None)).all()
    return {str(object_id) for (object_id,) in rows}


def _readiness(db: Session, study: ResearchStudy, action: str) -> list[str]:
    blockers: list[str] = []
    observe_amr = _is_observe_amr_study(study)
    if action == "submit_for_review":
        if not (study.objective or "").strip():
            blockers.append("Définir un objectif scientifique.")
        if not (study.hypothesis or "").strip():
            blockers.append("Définir une hypothèse explicite et vérifiable.")
    elif action == "approve_data":
        if observe_amr:
            required_items = (
                ("ethics_approval", "autorisation éthique ou dérogation documentée"),
                ("data_protection_plan", "plan de protection et pseudonymisation"),
                ("approved_clinical_protocol", "protocole clinique approuvé"),
            )
            for evidence_kind, label in required_items:
                if not _observe_amr_accepted_evidence(db, study.id, evidence_kind).filter(
                    ResearchEvidence.object_id.is_(None)
                ).first():
                    blockers.append(f"Preuve indépendante acceptée manquante : {label}.")
            capacity_sites = _observe_amr_sites_with_accepted_evidence(db, study.id, "site_capacity_audit")
            authorized_sites = _observe_amr_sites_with_accepted_evidence(db, study.id, "site_authorization")
            if not capacity_sites.intersection(authorized_sites):
                blockers.append("Aucun site ne possède simultanément un audit de capacité et une autorisation indépendamment acceptés.")
        else:
            variants = db.query(ResearchVariant).filter(ResearchVariant.study_id == study.id).count()
            targets = db.query(ResearchTarget).filter(ResearchTarget.study_id == study.id).count()
            if not variants and not targets:
                blockers.append("Ajouter au moins un variant ou une cible à l'étude.")
            for target in db.query(ResearchTarget).filter(ResearchTarget.study_id == study.id).all():
                if not (target.protein_sequence or "").strip():
                    blockers.append(f"La cible #{target.id} ne possède pas de séquence protéique.")
        pending_claims = db.query(ResearchEvidence).filter(
            ResearchEvidence.study_id == study.id,
            ResearchEvidence.evidence_status.in_(("documented_association", "experimentally_validated")),
            ResearchEvidence.review_status != "accepted",
        ).count()
        if pending_claims:
            blockers.append(
                f"{pending_claims} revendication(s) documentée(s)/expérimentale(s) attend(ent) une revue indépendante acceptée."
            )
    elif action == "submit_results":
        if observe_amr:
            eligible_episodes = db.query(ResearchClinicalEpisode).filter(
                ResearchClinicalEpisode.study_id == study.id,
                ResearchClinicalEpisode.eligibility_status == "eligible",
            ).count()
            if eligible_episodes == 0:
                blockers.append("Aucun épisode clinique éligible n'est enregistré pour l'analyse descriptive OBSERVE-AMR.")
        else:
            counts = _result_counts(db, study.id)
            if counts["computational_outputs"] == 0:
                blockers.append("Aucun résultat computationnel terminé ou comparaison calculée n'est disponible.")
    elif action == "complete_computational":
        if observe_amr:
            eligible_episodes = db.query(ResearchClinicalEpisode).filter(
                ResearchClinicalEpisode.study_id == study.id,
                ResearchClinicalEpisode.eligibility_status == "eligible",
            ).count()
            if eligible_episodes == 0:
                blockers.append("Impossible de clôturer une étude OBSERVE-AMR sans épisodes cliniques éligibles.")
        else:
            counts = _result_counts(db, study.id)
            if counts["computational_outputs"] == 0:
                blockers.append("Impossible de clôturer une étude sans résultat computationnel vérifiable.")
        pending_claims = db.query(ResearchEvidence).filter(
            ResearchEvidence.study_id == study.id,
            ResearchEvidence.evidence_status.in_(("documented_association", "experimentally_validated")),
            ResearchEvidence.review_status != "accepted",
        ).count()
        if pending_claims:
            blockers.append(
                f"{pending_claims} revendication(s) documentée(s)/expérimentale(s) ne sont pas qualifiées par une revue indépendante."
            )
    return blockers


def _serialize_event(event: ResearchWorkflowEvent) -> dict:
    return {
        "id": event.id,
        "study_id": event.study_id,
        "actor_id": event.actor_id,
        "from_state": event.from_state,
        "to_state": event.to_state,
        "action": event.action,
        "reason": event.reason,
        "payload": event.payload or {},
        "idempotency_key": event.idempotency_key,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


class WorkflowTransitionRequest(BaseModel):
    action: str = Field(..., min_length=3, max_length=60)
    reason: Optional[str] = Field(None, max_length=4000)


class WorkflowReviewRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=4000)


@router.get("/studies/{study_id}/workflow")
def get_workflow(
    study_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    study = _owned_study(db, study_id, user, lock=True)
    try:
        lifecycle_run, was_created = ensure_research_lifecycle_run(db, study)
    except WorkflowConflict as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if was_created:
        # One-time, additive import for studies created before HFSM integration.
        db.commit()
        db.refresh(lifecycle_run)
    events = (
        db.query(ResearchWorkflowEvent)
        .filter(ResearchWorkflowEvent.study_id == study_id)
        .order_by(ResearchWorkflowEvent.created_at.asc(), ResearchWorkflowEvent.id.asc())
        .limit(500)
        .all()
    )
    metadata = study.metadata_json or {}
    return {
        "success": True,
        "study_id": study_id,
        "state": study.status or "draft",
        "allowed_actions": allowed_actions(study.status or "draft"),
        "resume_state": metadata.get("workflow_resume_state"),
        "counts": _result_counts(db, study_id),
        "scientific_workflow": serialize_research_lifecycle_run(lifecycle_run),
        "events": [_serialize_event(item) for item in events],
    }


@router.post("/studies/{study_id}/workflow/review-data")
def review_study_data(
    study_id: int,
    body: WorkflowReviewRequest,
    db: Session = Depends(get_db),
    reviewer: User = Depends(get_current_user),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
):
    return _review_transition(study_id, "approve_data", body.reason, db, reviewer, idempotency_key)


@router.post("/studies/{study_id}/workflow/review-results")
def review_study_results(
    study_id: int,
    body: WorkflowReviewRequest,
    db: Session = Depends(get_db),
    reviewer: User = Depends(get_current_user),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
):
    return _review_transition(study_id, "complete_computational", body.reason, db, reviewer, idempotency_key)


@router.post("/studies/{study_id}/workflow/transitions")
def transition_workflow(
    study_id: int,
    body: WorkflowTransitionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
):
    study = _owned_study(db, study_id, user, lock=True)
    try:
        lifecycle_run, _ = ensure_research_lifecycle_run(db, study)
    except WorkflowConflict as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if idempotency_key:
        idempotency_key = idempotency_key.strip()
        if not idempotency_key or len(idempotency_key) > 128:
            raise HTTPException(status_code=422, detail="Idempotency-Key doit contenir 1 à 128 caractères.")
        existing = db.query(ResearchWorkflowEvent).filter(
            ResearchWorkflowEvent.study_id == study_id,
            ResearchWorkflowEvent.idempotency_key == idempotency_key,
        ).first()
        if existing:
            return {
                "success": True,
                "idempotent_replay": True,
                "state": study.status,
                "event": _serialize_event(existing),
                "scientific_workflow": serialize_research_lifecycle_run(lifecycle_run),
            }

    current_state = study.status or "draft"
    action = body.action.strip().lower()
    if action not in ACTION_DESCRIPTIONS:
        raise HTTPException(status_code=422, detail="Action de workflow inconnue.")
    if action in {"approve_data", "complete_computational"}:
        raise HTTPException(
            status_code=403,
            detail="Cette transition exige une décision d'un administrateur actif indépendant via la route de revue.",
        )

    resume_state = (study.metadata_json or {}).get("workflow_resume_state")
    decision = resolve_transition(current_state, action, resume_state=resume_state)
    if not decision.allowed:
        raise HTTPException(status_code=409, detail=decision.reason)

    if action in {"block", "cancel", "resume", "complete_computational"} and not (body.reason or "").strip():
        raise HTTPException(status_code=422, detail="Une justification est obligatoire pour cette transition.")

    blockers = _readiness(db, study, action)
    if blockers:
        raise HTTPException(status_code=409, detail={"message": "Préconditions scientifiques non satisfaites.", "blockers": blockers})

    metadata = dict(study.metadata_json or {})
    if action == "block":
        metadata["workflow_resume_state"] = current_state
    elif action == "resume":
        metadata.pop("workflow_resume_state", None)

    try:
        lifecycle_run = transition_research_lifecycle(
            db, study, action=action, expected_to_state=decision.to_state,
            actor_user_id=user.id, reason=(body.reason or "").strip() or None,
            idempotency_key=idempotency_key,
        )
    except WorkflowConflict as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    study.status = decision.to_state
    study.metadata_json = metadata
    study.updated_at = datetime.utcnow()
    event = ResearchWorkflowEvent(
        study_id=study_id,
        actor_id=user.id,
        from_state=current_state,
        to_state=decision.to_state,
        action=action,
        reason=(body.reason or "").strip() or None,
        payload={
            "description": ACTION_DESCRIPTIONS[action],
            "readiness": _result_counts(db, study_id),
            "policy_version": "research-study-fsm-v1",
        },
        idempotency_key=idempotency_key,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return {
        "success": True,
        "idempotent_replay": False,
        "state": study.status,
        "allowed_actions": allowed_actions(study.status),
        "event": _serialize_event(event),
        "scientific_workflow": serialize_research_lifecycle_run(lifecycle_run),
    }
