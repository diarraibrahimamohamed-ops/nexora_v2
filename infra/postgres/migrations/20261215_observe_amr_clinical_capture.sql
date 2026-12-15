-- OBSERVE-AMR clinical cascade capture v1.
-- Additive tables only. Existing ResearchStudy, evidence review and HFSM
-- lifecycle remain the governing study container; no existing rows are altered.
BEGIN;

CREATE TABLE IF NOT EXISTS research_clinical_episodes (
    id SERIAL PRIMARY KEY,
    study_id INT NOT NULL REFERENCES research_studies(id) ON DELETE RESTRICT,
    site_code VARCHAR(40) NOT NULL,
    subject_key VARCHAR(128) NOT NULL,
    episode_key VARCHAR(80) NOT NULL,
    syndrome_code VARCHAR(80) NOT NULL,
    syndrome_label VARCHAR(180),
    age_band VARCHAR(32) NOT NULL DEFAULT 'unknown',
    sex_category VARCHAR(24) NOT NULL DEFAULT 'not_recorded',
    severity_class VARCHAR(24) NOT NULL DEFAULT 'unknown',
    eligibility_status VARCHAR(20) NOT NULL DEFAULT 'eligible',
    eligibility_reason VARCHAR(1000),
    index_at TIMESTAMPTZ NOT NULL,
    symptom_onset_at TIMESTAMPTZ,
    followup_status VARCHAR(30) NOT NULL DEFAULT 'pending',
    followup_closed_at TIMESTAMPTZ,
    created_by INT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_research_clinical_episode_subject_episode UNIQUE(study_id, subject_key, episode_key),
    CONSTRAINT ck_research_clinical_episode_age_band CHECK(age_band IN ('0_28_days','29_days_11_months','1_4_years','5_14_years','15_17_years','18_49_years','50_plus','unknown')),
    CONSTRAINT ck_research_clinical_episode_sex_category CHECK(sex_category IN ('female','male','intersex','unknown','not_recorded')),
    CONSTRAINT ck_research_clinical_episode_severity CHECK(severity_class IN ('unknown','low','moderate','high','critical')),
    CONSTRAINT ck_research_clinical_episode_eligibility CHECK(eligibility_status IN ('eligible','ineligible','pending_review')),
    CONSTRAINT ck_research_clinical_episode_eligibility_reason CHECK(eligibility_status='eligible' OR (eligibility_reason IS NOT NULL AND length(trim(eligibility_reason))>0)),
    CONSTRAINT ck_research_clinical_episode_followup_status CHECK(followup_status IN ('pending','completed','lost_to_follow_up','withdrawn'))
);
CREATE INDEX IF NOT EXISTS ix_research_clinical_episodes_study_id ON research_clinical_episodes(study_id);
CREATE INDEX IF NOT EXISTS ix_research_clinical_episodes_site_code ON research_clinical_episodes(site_code);
CREATE INDEX IF NOT EXISTS ix_research_clinical_episode_study_site ON research_clinical_episodes(study_id,site_code);
CREATE INDEX IF NOT EXISTS ix_research_clinical_episode_study_eligibility ON research_clinical_episodes(study_id,eligibility_status);
CREATE INDEX IF NOT EXISTS ix_research_clinical_episode_index_at ON research_clinical_episodes(index_at);

CREATE TABLE IF NOT EXISTS research_care_events (
    id SERIAL PRIMARY KEY,
    episode_id INT NOT NULL REFERENCES research_clinical_episodes(id) ON DELETE RESTRICT,
    event_type VARCHAR(40) NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    care_level VARCHAR(24) NOT NULL DEFAULT 'unknown',
    source_type VARCHAR(32) NOT NULL,
    certainty VARCHAR(24) NOT NULL DEFAULT 'documented',
    source_reference VARCHAR(255),
    created_by INT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_research_care_event_type CHECK(event_type IN ('symptom_onset','first_contact','formal_consultation','referral','hospital_admission','antibiotic_prescribed','antibiotic_administered','treatment_changed','transfer','discharge','discharge_against_medical_advice','death','follow_up','clinical_improved','clinical_persistent','clinical_worsened','readmission','lost_to_follow_up')),
    CONSTRAINT ck_research_care_event_level CHECK(care_level IN ('community','primary','district','regional','tertiary','unknown')),
    CONSTRAINT ck_research_care_event_source CHECK(source_type IN ('patient_interview','clinical_record','facility_register','study_form','other')),
    CONSTRAINT ck_research_care_event_certainty CHECK(certainty IN ('documented','patient_reported','estimated','unknown'))
);
CREATE INDEX IF NOT EXISTS ix_research_care_events_episode_time ON research_care_events(episode_id,occurred_at);

CREATE TABLE IF NOT EXISTS research_antimicrobial_exposures (
    id SERIAL PRIMARY KEY,
    episode_id INT NOT NULL REFERENCES research_clinical_episodes(id) ON DELETE RESTRICT,
    exposure_class VARCHAR(32) NOT NULL,
    molecule VARCHAR(160),
    drug_class VARCHAR(120),
    indication_reported VARCHAR(255),
    dose_value NUMERIC(18,6),
    dose_unit VARCHAR(40),
    frequency VARCHAR(80),
    adherence_status VARCHAR(24) NOT NULL DEFAULT 'unknown',
    source_of_acquisition VARCHAR(32) NOT NULL DEFAULT 'unknown',
    route VARCHAR(40),
    reported_start_at TIMESTAMPTZ,
    reported_end_at TIMESTAMPTZ,
    source_type VARCHAR(32) NOT NULL,
    source_reference VARCHAR(255),
    timing_certainty VARCHAR(20) NOT NULL DEFAULT 'unknown',
    created_by INT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_research_antimicrobial_exposure_class CHECK(exposure_class IN ('none_reported','confirmed_documented','reported_unverified','unknown')),
    CONSTRAINT ck_research_antimicrobial_adherence CHECK(adherence_status IN ('adherent','nonadherent','partial','unknown','not_applicable')),
    CONSTRAINT ck_research_antimicrobial_acquisition_source CHECK(source_of_acquisition IN ('hospital','pharmacy','informal_vendor','community','leftover','other','unknown')),
    CONSTRAINT ck_research_antimicrobial_dose_unit_pair CHECK((dose_value IS NULL)=(dose_unit IS NULL)),
    CONSTRAINT ck_research_antimicrobial_dose_positive CHECK(dose_value IS NULL OR dose_value>0),
    CONSTRAINT ck_research_antimicrobial_source CHECK(source_type IN ('patient_interview','prescription','packaging','clinical_record','pharmacy_record','other_document','unknown')),
    CONSTRAINT ck_research_antimicrobial_timing_certainty CHECK(timing_certainty IN ('exact','approximate','unknown')),
    CONSTRAINT ck_research_antimicrobial_no_exposure_details CHECK(exposure_class NOT IN ('none_reported','unknown') OR (molecule IS NULL AND drug_class IS NULL AND indication_reported IS NULL AND dose_value IS NULL AND dose_unit IS NULL AND frequency IS NULL AND route IS NULL AND reported_start_at IS NULL AND reported_end_at IS NULL)),
    CONSTRAINT ck_research_antimicrobial_confirmed_source CHECK(exposure_class <> 'confirmed_documented' OR (source_type IN ('prescription','packaging','clinical_record','pharmacy_record','other_document') AND source_reference IS NOT NULL AND length(trim(source_reference))>0)),
    CONSTRAINT ck_research_antimicrobial_reported_source CHECK(exposure_class <> 'reported_unverified' OR source_type IN ('patient_interview','unknown')),
    CONSTRAINT ck_research_antimicrobial_none_reported_source CHECK(exposure_class <> 'none_reported' OR source_type='patient_interview'),
    CONSTRAINT ck_research_antimicrobial_unknown_source CHECK(exposure_class <> 'unknown' OR source_type='unknown'),
    CONSTRAINT ck_research_antimicrobial_time_order CHECK(reported_start_at IS NULL OR reported_end_at IS NULL OR reported_start_at<=reported_end_at)
);
CREATE INDEX IF NOT EXISTS ix_research_antimicrobial_exposure_episode ON research_antimicrobial_exposures(episode_id,exposure_class);
CREATE UNIQUE INDEX IF NOT EXISTS uq_research_antimicrobial_exclusive_episode
    ON research_antimicrobial_exposures(episode_id)
    WHERE exposure_class IN ('none_reported','unknown');

CREATE TABLE IF NOT EXISTS research_diagnostic_tests (
    id SERIAL PRIMARY KEY,
    episode_id INT NOT NULL REFERENCES research_clinical_episodes(id) ON DELETE RESTRICT,
    test_key VARCHAR(80) NOT NULL,
    test_type VARCHAR(32) NOT NULL,
    order_status VARCHAR(20) NOT NULL,
    specimen_status VARCHAR(20) NOT NULL DEFAULT 'not_collected',
    result_status VARCHAR(20) NOT NULL DEFAULT 'not_available',
    decision_reason VARCHAR(40),
    decision_notes VARCHAR(1000),
    specimen_failure_reason VARCHAR(40),
    specimen_failure_notes VARCHAR(1000),
    specimen_type VARCHAR(80),
    specimen_key VARCHAR(80),
    organism VARCHAR(180),
    isolate_key VARCHAR(80),
    ordered_at TIMESTAMPTZ,
    collected_at TIMESTAMPTZ,
    received_at TIMESTAMPTZ,
    result_at TIMESTAMPTZ,
    communicated_at TIMESTAMPTZ,
    method_name VARCHAR(160),
    method_version VARCHAR(80),
    source_type VARCHAR(32) NOT NULL DEFAULT 'clinical_record',
    source_reference VARCHAR(255),
    created_by INT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_research_diagnostic_test_key UNIQUE(episode_id,test_key),
    CONSTRAINT ck_research_diagnostic_test_type CHECK(test_type IN ('blood_culture','urine_culture','other_culture','molecular_assay','rapid_test','other')),
    CONSTRAINT ck_research_diagnostic_order_status CHECK(order_status IN ('not_ordered','ordered','cancelled')),
    CONSTRAINT ck_research_diagnostic_decision_reason CHECK(decision_reason IS NULL OR decision_reason IN ('not_clinically_indicated','clinician_decision','patient_refusal','cost_or_access','no_consumables','laboratory_unavailable','logistics_or_transport','cancelled_after_order','other')),
    CONSTRAINT ck_research_diagnostic_decision_reason_required CHECK((order_status='ordered' AND decision_reason IS NULL) OR (order_status='not_ordered' AND decision_reason IS NOT NULL) OR (order_status='cancelled' AND decision_reason='cancelled_after_order')),
    CONSTRAINT ck_research_diagnostic_specimen_failure_reason CHECK(specimen_failure_reason IS NULL OR specimen_failure_reason IN ('patient_refusal','insufficient_volume','collection_failed','no_consumables','staff_unavailable','transport_unavailable','specimen_rejected','other')),
    CONSTRAINT ck_research_diagnostic_specimen_failure_reason_required CHECK((specimen_status='not_collected' AND order_status='ordered' AND specimen_failure_reason IS NOT NULL) OR (specimen_status='rejected' AND specimen_failure_reason IS NOT NULL) OR (specimen_status IN ('collected','received','processed','not_applicable') AND specimen_failure_reason IS NULL) OR (specimen_status='not_collected' AND order_status IN ('not_ordered','cancelled') AND specimen_failure_reason IS NULL)),
    CONSTRAINT ck_research_diagnostic_specimen_status CHECK(specimen_status IN ('not_collected','collected','received','rejected','processed','not_applicable')),
    CONSTRAINT ck_research_diagnostic_result_status CHECK(result_status IN ('not_available','negative','positive','contaminated','inconclusive','invalid')),
    CONSTRAINT ck_research_diagnostic_source_type CHECK(source_type IN ('clinical_record','laboratory_record','facility_register','study_form','other')),
    CONSTRAINT ck_research_diagnostic_not_ordered_consistency CHECK(order_status <> 'not_ordered' OR (specimen_status IN ('not_collected','not_applicable') AND result_status='not_available' AND ordered_at IS NULL)),
    CONSTRAINT ck_research_diagnostic_cancelled_consistency CHECK(order_status <> 'cancelled' OR (specimen_status IN ('not_collected','not_applicable') AND result_status='not_available' AND ordered_at IS NOT NULL)),
    CONSTRAINT ck_research_diagnostic_order_timestamp CHECK(order_status='not_ordered' OR ordered_at IS NOT NULL),
    CONSTRAINT ck_research_diagnostic_specimen_collection CHECK(specimen_status NOT IN ('collected','received','rejected','processed') OR (specimen_key IS NOT NULL AND collected_at IS NOT NULL)),
    CONSTRAINT ck_research_diagnostic_specimen_receipt CHECK(specimen_status NOT IN ('received','rejected','processed') OR received_at IS NOT NULL),
    CONSTRAINT ck_research_diagnostic_no_result_consistency CHECK(result_status <> 'not_available' OR (result_at IS NULL AND communicated_at IS NULL AND organism IS NULL AND isolate_key IS NULL)),
    CONSTRAINT ck_research_diagnostic_interpretable_result CHECK(result_status NOT IN ('negative','positive','contaminated','inconclusive') OR (specimen_status='processed' AND result_at IS NOT NULL)),
    CONSTRAINT ck_research_diagnostic_positive_organism CHECK(result_status <> 'positive' OR (organism IS NOT NULL AND length(trim(organism))>0)),
    CONSTRAINT ck_research_diagnostic_isolate_consistency CHECK(isolate_key IS NULL OR (result_status='positive' AND organism IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS ix_research_diagnostic_tests_episode_result ON research_diagnostic_tests(episode_id,result_status);
CREATE INDEX IF NOT EXISTS ix_research_diagnostic_tests_type_status ON research_diagnostic_tests(test_type,specimen_status,result_status);

CREATE TABLE IF NOT EXISTS research_ast_results (
    id SERIAL PRIMARY KEY,
    diagnostic_test_id INT NOT NULL REFERENCES research_diagnostic_tests(id) ON DELETE RESTRICT,
    isolate_key VARCHAR(80) NOT NULL,
    organism VARCHAR(180) NOT NULL,
    antibiotic_name VARCHAR(160) NOT NULL,
    interpretation VARCHAR(8) NOT NULL,
    mic_value NUMERIC(18,6),
    mic_unit VARCHAR(32),
    method_name VARCHAR(120) NOT NULL,
    breakpoint_standard VARCHAR(12) NOT NULL,
    breakpoint_version VARCHAR(80) NOT NULL,
    created_by INT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_research_ast_result_breakpoint UNIQUE(diagnostic_test_id,isolate_key,antibiotic_name,breakpoint_standard,breakpoint_version),
    CONSTRAINT ck_research_ast_interpretation CHECK(interpretation IN ('S','I','R','SDD','NS')),
    CONSTRAINT ck_research_ast_standard CHECK(breakpoint_standard IN ('EUCAST','CLSI','OTHER')),
    CONSTRAINT ck_research_ast_mic_positive CHECK(mic_value IS NULL OR mic_value>0),
    CONSTRAINT ck_research_ast_mic_unit_pair CHECK((mic_value IS NULL)=(mic_unit IS NULL))
);
CREATE INDEX IF NOT EXISTS ix_research_ast_antibiotic_standard ON research_ast_results(antibiotic_name,breakpoint_standard,breakpoint_version);

COMMIT;
