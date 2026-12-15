"""Pseudonymized clinical observation records for the OBSERVE-AMR research profile.

These tables are descriptive research records, not an EHR. They intentionally
exclude direct patient identifiers and preserve diagnostic process states
separately from microbiological results.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)

from app.database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class ResearchClinicalEpisode(Base):
    __tablename__ = "research_clinical_episodes"

    id = Column(Integer, primary_key=True, index=True)
    study_id = Column(
        Integer,
        ForeignKey("research_studies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    site_code = Column(String(40), nullable=False, index=True)
    subject_key = Column(String(128), nullable=False)
    episode_key = Column(String(80), nullable=False)
    syndrome_code = Column(String(80), nullable=False)
    syndrome_label = Column(String(180), nullable=True)
    age_band = Column(String(32), nullable=False, default="unknown")
    sex_category = Column(String(24), nullable=False, default="not_recorded")
    severity_class = Column(String(24), nullable=False, default="unknown")
    eligibility_status = Column(String(20), nullable=False, default="eligible", index=True)
    eligibility_reason = Column(String(1000), nullable=True)
    index_at = Column(DateTime(timezone=True), nullable=False, index=True)
    symptom_onset_at = Column(DateTime(timezone=True), nullable=True)
    followup_status = Column(String(30), nullable=False, default="pending", index=True)
    followup_closed_at = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    __table_args__ = (
        UniqueConstraint(
            "study_id", "subject_key", "episode_key",
            name="uq_research_clinical_episode_subject_episode",
        ),
        CheckConstraint(
            "age_band IN ('0_28_days','29_days_11_months','1_4_years',"
            "'5_14_years','15_17_years','18_49_years','50_plus','unknown')",
            name="ck_research_clinical_episode_age_band",
        ),
        CheckConstraint(
            "sex_category IN ('female','male','intersex','unknown','not_recorded')",
            name="ck_research_clinical_episode_sex_category",
        ),
        CheckConstraint(
            "severity_class IN ('unknown','low','moderate','high','critical')",
            name="ck_research_clinical_episode_severity",
        ),
        CheckConstraint(
            "eligibility_status IN ('eligible','ineligible','pending_review')",
            name="ck_research_clinical_episode_eligibility",
        ),
        CheckConstraint(
            "eligibility_status = 'eligible' OR "
            "(eligibility_reason IS NOT NULL AND length(trim(eligibility_reason)) > 0)",
            name="ck_research_clinical_episode_eligibility_reason",
        ),
        CheckConstraint(
            "followup_status IN ('pending','completed','lost_to_follow_up','withdrawn')",
            name="ck_research_clinical_episode_followup_status",
        ),
        Index("ix_research_clinical_episode_study_site", "study_id", "site_code"),
        Index("ix_research_clinical_episode_study_eligibility", "study_id", "eligibility_status"),
    )


class ResearchCareEvent(Base):
    """Append-only timeline event for the patient's care pathway."""

    __tablename__ = "research_care_events"

    id = Column(Integer, primary_key=True, index=True)
    episode_id = Column(
        Integer,
        ForeignKey("research_clinical_episodes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    event_type = Column(String(40), nullable=False, index=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False, index=True)
    care_level = Column(String(24), nullable=False, default="unknown")
    source_type = Column(String(32), nullable=False)
    certainty = Column(String(24), nullable=False, default="documented")
    source_reference = Column(String(255), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    __table_args__ = (
        CheckConstraint(
            "event_type IN ('symptom_onset','first_contact','formal_consultation','referral',"
            "'hospital_admission','antibiotic_prescribed','antibiotic_administered',"
            "'treatment_changed','transfer','discharge','discharge_against_medical_advice','death','follow_up',"
            "'clinical_improved','clinical_persistent','clinical_worsened',"
            "'readmission','lost_to_follow_up')",
            name="ck_research_care_event_type",
        ),
        CheckConstraint(
            "care_level IN ('community','primary','district','regional','tertiary','unknown')",
            name="ck_research_care_event_level",
        ),
        CheckConstraint(
            "source_type IN ('patient_interview','clinical_record','facility_register','study_form','other')",
            name="ck_research_care_event_source",
        ),
        CheckConstraint(
            "certainty IN ('documented','patient_reported','estimated','unknown')",
            name="ck_research_care_event_certainty",
        ),
        Index("ix_research_care_events_episode_time", "episode_id", "occurred_at"),
    )


class ResearchAntimicrobialExposure(Base):
    """Pre-admission antibiotic history with explicit evidence/measurement class."""

    __tablename__ = "research_antimicrobial_exposures"

    id = Column(Integer, primary_key=True, index=True)
    episode_id = Column(
        Integer,
        ForeignKey("research_clinical_episodes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    exposure_class = Column(String(32), nullable=False, index=True)
    molecule = Column(String(160), nullable=True)
    drug_class = Column(String(120), nullable=True)
    indication_reported = Column(String(255), nullable=True)
    dose_value = Column(Numeric(18, 6), nullable=True)
    dose_unit = Column(String(40), nullable=True)
    frequency = Column(String(80), nullable=True)
    adherence_status = Column(String(24), nullable=False, default="unknown")
    source_of_acquisition = Column(String(32), nullable=False, default="unknown")
    route = Column(String(40), nullable=True)
    reported_start_at = Column(DateTime(timezone=True), nullable=True)
    reported_end_at = Column(DateTime(timezone=True), nullable=True)
    source_type = Column(String(32), nullable=False)
    source_reference = Column(String(255), nullable=True)
    timing_certainty = Column(String(20), nullable=False, default="unknown")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    __table_args__ = (
        CheckConstraint(
            "exposure_class IN ('none_reported','confirmed_documented','reported_unverified','unknown')",
            name="ck_research_antimicrobial_exposure_class",
        ),
        CheckConstraint(
            "adherence_status IN ('adherent','nonadherent','partial','unknown','not_applicable')",
            name="ck_research_antimicrobial_adherence",
        ),
        CheckConstraint(
            "source_of_acquisition IN ('hospital','pharmacy','informal_vendor','community','leftover','other','unknown')",
            name="ck_research_antimicrobial_acquisition_source",
        ),
        CheckConstraint(
            "(dose_value IS NULL) = (dose_unit IS NULL)",
            name="ck_research_antimicrobial_dose_unit_pair",
        ),
        CheckConstraint(
            "dose_value IS NULL OR dose_value > 0",
            name="ck_research_antimicrobial_dose_positive",
        ),
        CheckConstraint(
            "source_type IN ('patient_interview','prescription','packaging','clinical_record',"
            "'pharmacy_record','other_document','unknown')",
            name="ck_research_antimicrobial_source",
        ),
        CheckConstraint(
            "timing_certainty IN ('exact','approximate','unknown')",
            name="ck_research_antimicrobial_timing_certainty",
        ),
        CheckConstraint(
            "exposure_class NOT IN ('none_reported','unknown') OR "
            "(molecule IS NULL AND drug_class IS NULL AND indication_reported IS NULL "
            "AND dose_value IS NULL AND dose_unit IS NULL AND frequency IS NULL AND route IS NULL "
            "AND reported_start_at IS NULL AND reported_end_at IS NULL)",
            name="ck_research_antimicrobial_no_exposure_details",
        ),
        CheckConstraint(
            "exposure_class <> 'confirmed_documented' OR "
            "(source_type IN ('prescription','packaging','clinical_record','pharmacy_record','other_document') "
            "AND source_reference IS NOT NULL AND length(trim(source_reference)) > 0)",
            name="ck_research_antimicrobial_confirmed_source",
        ),
        CheckConstraint(
            "exposure_class <> 'reported_unverified' OR source_type IN ('patient_interview','unknown')",
            name="ck_research_antimicrobial_reported_source",
        ),
        CheckConstraint(
            "exposure_class <> 'none_reported' OR source_type = 'patient_interview'",
            name="ck_research_antimicrobial_none_reported_source",
        ),
        CheckConstraint(
            "exposure_class <> 'unknown' OR source_type = 'unknown'",
            name="ck_research_antimicrobial_unknown_source",
        ),
        CheckConstraint(
            "reported_start_at IS NULL OR reported_end_at IS NULL OR reported_start_at <= reported_end_at",
            name="ck_research_antimicrobial_time_order",
        ),
        Index("ix_research_antimicrobial_exposure_episode", "episode_id", "exposure_class"),
        Index(
            "uq_research_antimicrobial_exclusive_episode",
            "episode_id",
            unique=True,
            postgresql_where=text("exposure_class IN ('none_reported','unknown')"),
            sqlite_where=text("exposure_class IN ('none_reported','unknown')"),
        ),
    )


class ResearchDiagnosticTest(Base):
    """One ordered or considered diagnostic test; process and result stay distinct."""

    __tablename__ = "research_diagnostic_tests"

    id = Column(Integer, primary_key=True, index=True)
    episode_id = Column(
        Integer,
        ForeignKey("research_clinical_episodes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    test_key = Column(String(80), nullable=False)
    test_type = Column(String(32), nullable=False)
    order_status = Column(String(20), nullable=False)
    specimen_status = Column(String(20), nullable=False, default="not_collected")
    result_status = Column(String(20), nullable=False, default="not_available")
    decision_reason = Column(String(40), nullable=True)
    decision_notes = Column(String(1000), nullable=True)
    specimen_failure_reason = Column(String(40), nullable=True)
    specimen_failure_notes = Column(String(1000), nullable=True)
    specimen_type = Column(String(80), nullable=True)
    specimen_key = Column(String(80), nullable=True)
    organism = Column(String(180), nullable=True)
    isolate_key = Column(String(80), nullable=True)
    ordered_at = Column(DateTime(timezone=True), nullable=True)
    collected_at = Column(DateTime(timezone=True), nullable=True)
    received_at = Column(DateTime(timezone=True), nullable=True)
    result_at = Column(DateTime(timezone=True), nullable=True)
    communicated_at = Column(DateTime(timezone=True), nullable=True)
    method_name = Column(String(160), nullable=True)
    method_version = Column(String(80), nullable=True)
    source_type = Column(String(32), nullable=False, default="clinical_record")
    source_reference = Column(String(255), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    __table_args__ = (
        UniqueConstraint("episode_id", "test_key", name="uq_research_diagnostic_test_key"),
        CheckConstraint(
            "test_type IN ('blood_culture','urine_culture','other_culture','molecular_assay','rapid_test','other')",
            name="ck_research_diagnostic_test_type",
        ),
        CheckConstraint(
            "order_status IN ('not_ordered','ordered','cancelled')",
            name="ck_research_diagnostic_order_status",
        ),
        CheckConstraint(
            "decision_reason IS NULL OR decision_reason IN ('not_clinically_indicated','clinician_decision','patient_refusal','cost_or_access','no_consumables','laboratory_unavailable','logistics_or_transport','cancelled_after_order','other')",
            name="ck_research_diagnostic_decision_reason",
        ),
        CheckConstraint(
            "(order_status = 'ordered' AND decision_reason IS NULL) OR "
            "(order_status = 'not_ordered' AND decision_reason IS NOT NULL) OR "
            "(order_status = 'cancelled' AND decision_reason = 'cancelled_after_order')",
            name="ck_research_diagnostic_decision_reason_required",
        ),
        CheckConstraint(
            "specimen_failure_reason IS NULL OR specimen_failure_reason IN ('patient_refusal','insufficient_volume','collection_failed','no_consumables','staff_unavailable','transport_unavailable','specimen_rejected','other')",
            name="ck_research_diagnostic_specimen_failure_reason",
        ),
        CheckConstraint(
            "(specimen_status = 'not_collected' AND order_status = 'ordered' AND specimen_failure_reason IS NOT NULL) "
            "OR (specimen_status = 'rejected' AND specimen_failure_reason IS NOT NULL) "
            "OR (specimen_status IN ('collected','received','processed','not_applicable') AND specimen_failure_reason IS NULL) "
            "OR (specimen_status = 'not_collected' AND order_status IN ('not_ordered','cancelled') AND specimen_failure_reason IS NULL)",
            name="ck_research_diagnostic_specimen_failure_reason_required",
        ),
        CheckConstraint(
            "specimen_status IN ('not_collected','collected','received','rejected','processed','not_applicable')",
            name="ck_research_diagnostic_specimen_status",
        ),
        CheckConstraint(
            "result_status IN ('not_available','negative','positive','contaminated','inconclusive','invalid')",
            name="ck_research_diagnostic_result_status",
        ),
        CheckConstraint(
            "source_type IN ('clinical_record','laboratory_record','facility_register','study_form','other')",
            name="ck_research_diagnostic_source_type",
        ),
        CheckConstraint(
            "order_status <> 'not_ordered' OR "
            "(specimen_status IN ('not_collected','not_applicable') AND result_status = 'not_available' "
            "AND ordered_at IS NULL)",
            name="ck_research_diagnostic_not_ordered_consistency",
        ),
        CheckConstraint(
            "order_status <> 'cancelled' OR "
            "(specimen_status IN ('not_collected','not_applicable') AND result_status = 'not_available' "
            "AND ordered_at IS NOT NULL)",
            name="ck_research_diagnostic_cancelled_consistency",
        ),
        CheckConstraint(
            "order_status = 'not_ordered' OR ordered_at IS NOT NULL",
            name="ck_research_diagnostic_order_timestamp",
        ),
        CheckConstraint(
            "specimen_status NOT IN ('collected','received','rejected','processed') OR "
            "(specimen_key IS NOT NULL AND collected_at IS NOT NULL)",
            name="ck_research_diagnostic_specimen_collection",
        ),
        CheckConstraint(
            "specimen_status NOT IN ('received','rejected','processed') OR received_at IS NOT NULL",
            name="ck_research_diagnostic_specimen_receipt",
        ),
        CheckConstraint(
            "result_status <> 'not_available' OR "
            "(result_at IS NULL AND communicated_at IS NULL AND organism IS NULL AND isolate_key IS NULL)",
            name="ck_research_diagnostic_no_result_consistency",
        ),
        CheckConstraint(
            "result_status NOT IN ('negative','positive','contaminated','inconclusive') OR "
            "(specimen_status = 'processed' AND result_at IS NOT NULL)",
            name="ck_research_diagnostic_interpretable_result",
        ),
        CheckConstraint(
            "result_status <> 'positive' OR (organism IS NOT NULL AND length(trim(organism)) > 0)",
            name="ck_research_diagnostic_positive_organism",
        ),
        CheckConstraint(
            "isolate_key IS NULL OR (result_status = 'positive' AND organism IS NOT NULL)",
            name="ck_research_diagnostic_isolate_consistency",
        ),
        Index("ix_research_diagnostic_tests_episode_result", "episode_id", "result_status"),
        Index("ix_research_diagnostic_tests_type_status", "test_type", "specimen_status", "result_status"),
    )


class ResearchASTResult(Base):
    """Phenotypic susceptibility interpretation tied to a named standard/version."""

    __tablename__ = "research_ast_results"

    id = Column(Integer, primary_key=True, index=True)
    diagnostic_test_id = Column(
        Integer,
        ForeignKey("research_diagnostic_tests.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    isolate_key = Column(String(80), nullable=False)
    organism = Column(String(180), nullable=False)
    antibiotic_name = Column(String(160), nullable=False)
    interpretation = Column(String(8), nullable=False)
    mic_value = Column(Numeric(18, 6), nullable=True)
    mic_unit = Column(String(32), nullable=True)
    method_name = Column(String(120), nullable=False)
    breakpoint_standard = Column(String(12), nullable=False)
    breakpoint_version = Column(String(80), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    __table_args__ = (
        UniqueConstraint(
            "diagnostic_test_id", "isolate_key", "antibiotic_name",
            "breakpoint_standard", "breakpoint_version",
            name="uq_research_ast_result_breakpoint",
        ),
        CheckConstraint(
            "interpretation IN ('S','I','R','SDD','NS')",
            name="ck_research_ast_interpretation",
        ),
        CheckConstraint(
            "breakpoint_standard IN ('EUCAST','CLSI','OTHER')",
            name="ck_research_ast_standard",
        ),
        CheckConstraint(
            "mic_value IS NULL OR mic_value > 0",
            name="ck_research_ast_mic_positive",
        ),
        CheckConstraint(
            "(mic_value IS NULL) = (mic_unit IS NULL)",
            name="ck_research_ast_mic_unit_pair",
        ),
        Index("ix_research_ast_antibiotic_standard", "antibiotic_name", "breakpoint_standard", "breakpoint_version"),
    )
