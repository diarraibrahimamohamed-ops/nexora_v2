# OBSERVE-AMR — integration profile for N3XORA

**Profile:** \`observe_amr_sahel_v1\`, version \`1.0.0\`  
**Readiness:** pilot preparation only; patient-level capture is blocked until the independent study and site gates are satisfied.

## Research objective and limits

OBSERVE-AMR is designed to describe how care pathways, pre-admission antimicrobial exposure, diagnostic decisions, specimen handling and laboratory capacity shape the microbiology observations available in selected Malian hospital sites. The first operational scope is one or two sites selected after a documented capacity audit.

This profile does not replace Mali's existing AMR surveillance system. It does not estimate national AMR prevalence, infer infection among untested patients from culture data, attribute an individual treatment failure to resistance, or estimate causal effects of antibiotic strategies in the initial pilot.

## Existing N3XORA components reused

The implementation attaches to the existing \`ResearchStudy\` record and its versioned research-profile snapshot. It reuses the study HFSM and \`ResearchEvidence\` independent-review registry. No parallel study manager, separate workflow engine, EHR or new microservice is introduced.

## Clinical observation model

| Record | Purpose |
|---|---|
| \`ResearchClinicalEpisode\` | Pseudonymized episode, site, syndrome, age band, severity, eligibility, time index and follow-up state. |
| \`ResearchCareEvent\` | Append-only dated events spanning symptom onset, first contact, consultation, referral, admission, antimicrobial decisions, treatment changes, transfer, discharge, death and follow-up. |
| \`ResearchAntimicrobialExposure\` | Pre-admission exposure class, molecule/class where known, reported indication, dose/frequency/route, adherence, acquisition source, timing and supporting source. |
| \`ResearchDiagnosticTest\` | Test decision, reason, prescription, collection, receipt, rejection, processing, result and communication timestamps kept distinct. |
| \`ResearchASTResult\` | Phenotypic interpretation linked to a positive isolate, organism, antibiotic, method and explicit breakpoint standard/version. |
| \`ResearchEvidence\` | Ethical authorization, data-protection plan, approved clinical protocol, site capacity audit and site authorization with independent review. |

The capture tables do not contain names, patient record numbers, phone numbers, addresses or dates of birth. \`subject_key\`, \`episode_key\`, \`specimen_key\` and \`isolate_key\` must be study-specific pseudonymized keys generated and retained under the approved data-protection plan. A key-length or pattern check is not proof of anonymization; the re-identification key, if any, must remain outside this application under the institution's controlled procedure.

## Governance and workflow

Before an episode can be created, the study must be in the HFSM \`analysis\` state and have independently accepted \`ResearchEvidence\` for:
- \`ethics_approval\` (or a formally documented authorized waiver);
- \`data_protection_plan\`;
- \`approved_clinical_protocol\`;
- \`site_capacity_audit\` for the selected \`site_code\`;
- \`site_authorization\` for the selected \`site_code\`.

The evidence reviewer must be an active administrator distinct from the evidence creator. The workflow readiness policy requires the study-level approvals and at least one site with both a reviewed capacity audit and a reviewed authorization before \`approve_data\` is permitted.

The study's syndrome, age thresholds, inclusion/exclusion rules, index time, follow-up window, outcome definitions and analysis DAG must be set with the local clinical and laboratory partners before prospective enrolment. No specific hospital is treated as available merely because it has appeared in earlier surveillance publications.

## API

Routes are exposed under \`/api/v1\`, require authenticated ownership of the study and are limited to this profile:
- \`POST /research/studies/{study_id}/clinical-episodes\`
- \`GET /research/studies/{study_id}/clinical-episodes\`
- \`GET /research/studies/{study_id}/clinical-episodes/{episode_id}\`
- \`POST /research/studies/{study_id}/clinical-episodes/{episode_id}/care-events\`
- \`POST /research/studies/{study_id}/clinical-episodes/{episode_id}/antimicrobial-exposures\`
- \`POST /research/studies/{study_id}/clinical-episodes/{episode_id}/diagnostic-tests\`
- \`POST /research/studies/{study_id}/clinical-episodes/{episode_id}/diagnostic-tests/{test_id}/ast-results\`
- \`GET /research/studies/{study_id}/observe-amr/summary\`

Care events are append-only in this API. The data-capture contract keeps a missing diagnostic decision record distinct from a documented non-order. A prescribed-but-uncollected test requires a reason; a rejected specimen also requires a reason. All event and test timestamps must include an explicit timezone.

## Denominators and interpretation

- **Episode diagnostic coverage:** eligible episodes with a specimen actually collected / all eligible episodes in the selected study/site. A prescription without collection is not in the numerator.
- **Culture positivity:** positive processed and interpretable cultures / positive plus negative processed and interpretable cultures. Rejected, contaminated, invalid, inconclusive and unavailable results are not silently treated as negative.
- **AST distribution:** S, I, R, SDD and NS are retained separately and summarized by organism, antibiotic, standard and breakpoint version. The \`R\` fraction is explicitly R-only; it is not calculated by merging I into R.
- **A_pre:** \`confirmed_documented\`, \`reported_unverified\`, \`none_reported\` and \`unknown\` remain distinct. "Unknown" is never treated as "no exposure".
- **Unrecorded diagnostic decision:** episodes without a decision record are enumerated separately and are not reclassified as a documented "not tested" episode.

Site and syndrome strata must be retained in analysis exports. Simple proportions should be accompanied by confidence intervals in a later validated reporting layer; the initial summary endpoint exposes counts and proportions and should not be mistaken for a fully adjusted causal estimator.

## Staged research plan

1. **Feasibility / retrospective audit:** map clinical registers, eligible-episode denominators, patient–laboratory linkage, diagnostic decisions, timestamps, laboratory quality procedures, staffing, equipment, consumables and transport. The proposal gives an indicative 6–12-month record window and approximately 8–12 weeks for this audit, conditional on access and data quality.
2. **Prospective feasibility pilot:** short consecutive capture in one or two approved sites, without adding research-mandated cultures beyond usual clinical care. The proposal suggests an indicative 8–12-week pilot.
3. **Go / no-go review:** the proposal suggests initial management thresholds of at least 80% denominator capture, 90% key-field completeness and 80% capture of the pre-admission exposure history. These are project decision thresholds, not universal scientific standards.
4. **Methodological extension:** only after data-quality assessment, develop the observation/selection model, sensitivity analyses across support/coverage regimes (including the proposal's 1/5/10/20% scenarios), and a prespecified DAG for the selected syndrome.
5. **Causal treatment analysis:** defer target-trial emulation and time-varying confounding methods until exposure, time-zero, treatment strategies, outcomes and support are demonstrably adequate.
6. **One Health:** defer attribution between human, animal and environmental sources until paired multisectoral sampling and appropriate molecular/genomic evidence are available.

## Validation boundaries

Automated tests can validate schema constraints, authorization gates, endpoint behaviour, state transitions and denominator calculations. They cannot validate hospital capacity, clinical definitions, data completeness, laboratory performance, microbiological SOPs, causal identification assumptions or external reproducibility. Those require review by the participating hospitals, clinicians, microbiologists, institutional ethics authorities and data-protection leads.
