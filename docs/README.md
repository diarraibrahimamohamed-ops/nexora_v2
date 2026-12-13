# N3XORA documentation

The canonical project overview, feature summary and Docker setup are maintained in the [repository README](../README.md).

This directory contains the technical documentation and scientific runbooks. Documents record implementation scope and validation limits; a passing software test suite must not be interpreted as experimental or clinical validation.

## Operations and setup
- [Demo environment](DEMO.md)
- [Docker API readiness](DOCKER_API_READINESS.md)
- [AMRFinderPlus setup](AMRFINDERPLUS_SETUP.md)
- [N3XORA-Sahel BioEvidence runbook](N3XORA_SAHEL_BIOEVIDENCE_RUNBOOK.md)
- [N3XORA-Sahel implementation notes](N3XORA_SAHEL_BIOEVIDENCE_IMPLEMENTATION.md)

## Scientific provenance and workflow orchestration
- [Scientific provenance core — Phase 1F](SCIENTIFIC_PROVENANCE_CORE_PHASE1F.md)
- [Scientific workflow core — Phase 1A](SCIENTIFIC_WORKFLOW_CORE_PHASE1A.md)
- [Scientific workflow core — Phase 1B](SCIENTIFIC_WORKFLOW_CORE_PHASE1B.md)
- [Scientific workflow core — Phase 1C](SCIENTIFIC_WORKFLOW_CORE_PHASE1C.md)
- [Scientific workflow core — Phase 1D](SCIENTIFIC_WORKFLOW_CORE_PHASE1D.md)
- [Scientific workflow core — Phase 1E](SCIENTIFIC_WORKFLOW_CORE_PHASE1E.md)
- [Research workflow — Sahel Phase 1](RESEARCH_WORKFLOW_SAHEL_PHASE1.md)
- [Research architecture — Phase 1](RESEARCH_ARCHITECTURE_PHASE1.md)
- [Research FSM and transactional outbox](RESEARCH_FSM_OUTBOX.md)

## PhytoEvidence
- [Phase 1L source registry](PHYTOEVIDENCE_PHASE1L_SOURCE_REGISTRY.md)
- [Phase 1L-B taxonomic resolution](PHYTOEVIDENCE_PHASE1L_TAXONOMIC_RESOLUTION.md)
- [Phase 1L-C plant–compound occurrence evidence](PHYTOEVIDENCE_PHASE1L_OCCURRENCE_EVIDENCE.md)
- [Phase 1L-D integrated evidence view](PHYTOEVIDENCE_PHASE1L_INTEGRATION.md)
- [Phase 1L-E experimental bioactivity linkage](PHYTOEVIDENCE_PHASE1L_BIOACTIVITY_LINKAGE.md)

## LC-MS/MS
- [Experimental domain and provenance — Phase 1G](LCMSMS_EXPERIMENTAL_DOMAIN_PHASE1G.md)
- [mzML processing and spectral matching — Phase 1H](LCMSMS_ENGINE_PHASE1H.md)
- [Batch quality control — Phase 1I](LCMSMS_VALIDATION_PHASE1I.md)
- [Injection alignment and QC-RLSC — Phase 1J](LCMSMS_ALIGNMENT_PHASE1J.md)
- [Experimental qualification protocol — Phase 1K](../benchmarks/lcmsms/phase1k/README.md)

## Molecular modelling and research
- [Docking audit — Phase 1](DOCKING_AUDIT_PHASE1.md)
- [ASP scientific benchmark — Phase 4](ASP_SCIENTIFIC_BENCHMARK_PHASE4.md)
- [ASP scientific benchmark — Phase 5](ASP_SCIENTIFIC_BENCHMARK_PHASE5.md)
- [ASP real benchmark — Phase 6](ASP_REAL_BENCHMARK_PHASE6.md)
- [ASP real benchmark — Phase 7](ASP_REAL_BENCHMARK_PHASE7.md)
- [Research structure pipeline — Phase 3](RESEARCH_PHASE3_STRUCTURE_PIPELINE.md)
- [Research WT/variant comparison — Phase 4](RESEARCH_PHASE4_STRUCTURAL_COMPARISON.md)
- [Research virtual screening — Phase 7](RESEARCH_PHASE7_VIRTUAL_SCREENING.md)

## Validation and audits
- [Release validation report](RELEASE_VALIDATION_REPORT.md)
- [Experimental evidence model](EXPERIMENTAL_EVIDENCE.md)
- [Experimental analytics](EXPERIMENTAL_ANALYTICS.md)
- [Heuristic scientific hardening — Phase 9](HEURISTICS_SCIENTIFIC_HARDENING_PHASE9.md)
- [Strategic architecture audit — Phase 0](STRATEGIC_ARCHITECTURE_AUDIT_PHASE0.md)

## Documentation assets

The canonical logo and curated application screenshots for Markdown documentation are stored in [assets](assets/). Application runtime images remain in <code>../frontend/images/</code>. Legacy top-level image paths are retained for existing release manifests and historical document links.

## Scientific limitations

N3XORA distinguishes software behaviour, computational hypotheses, documented associations and experimental observations. A docking score is not a measured affinity; a genotypic AMR marker is not an antibiogram; and a curated botanical occurrence record is not evidence of therapeutic efficacy. Consult the relevant phase document for the scope and validation status of each workflow.
