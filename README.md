<!-- Canonical N3XORA repository overview. Keep claims aligned with implementation and validation status. -->
<h1 align="center">N3XORA v2</h1>
<p align="center"><strong>An evidence-traceable bioinformatics and computational research platform.</strong></p>

<p align="center">
  <a href="https://github.com/diarraibrahimamohamed-ops/nexora_v2/actions/workflows/n3xora-bioevidence-tests.yml"><img src="https://github.com/diarraibrahimamohamed-ops/nexora_v2/actions/workflows/n3xora-bioevidence-tests.yml/badge.svg?branch=main" alt="BioEvidence CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0-blue.svg" alt="Apache License 2.0"></a>
  <a href="https://doi.org/10.5281/zenodo.23950814"><img src="https://zenodo.org/badge/1372364149.svg" alt="Zenodo DOI"></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge-Docker-Compose-2496ED?logo=docker&logoColor=white" alt="Docker Compose">
</p>

---

## Overview

**N3XORA** is an actively developed research platform combining molecular sequence analysis, variant-oriented research workflows, molecular docking, antimicrobial-resistance evidence, and phytochemical / LC-MS/MS data workflows.

Version 2 is delivered as a modular Docker Compose application. FastAPI exposes the scientific and operational APIs; PostgreSQL stores application data, provenance records and workflow state; Redis brokers asynchronous jobs; Celery workers execute longer-running analyses; and Nginx serves the web interface and routes API requests.

The platform is designed to make computational work inspectable: inputs, references, parameters, execution records and evidence status matter as much as the resulting score or visualization.

## At a glance

| Area | Current scope |
|---|---|
| Sequence bioinformatics | NCBI Entrez acquisition, DNA/RNA analysis, sequence statistics, transcription and translation |
| Variant research | Traceable variant and target records, with an explicit variant-to-protein bridge |
| Molecular modelling | Structure provenance, pocket-oriented workflows, AutoDock Vina docking and 3D visualization |
| Antimicrobial resistance | Genotypic determinant reporting with method and evidence context; AMRFinderPlus support |
| HSA | Exploratory, composition-based heuristic stability indicators; no quantum calculation |
| LC-MS/MS | OpenMS / matchms processing, quality-control reporting, injection alignment and QC-RLSC |
| PhytoEvidence | Source registry, WCVP taxonomy, plant–compound occurrence evidence and assay linkage |
| Research orchestration | Versioned scientific workflows, review gates, provenance manifests and audit history |

## Application preview

These are curated documentation assets. The application's runtime images remain in the frontend directory.

<p align="center">
  <img src="docs/assets/screenshots/sequence-search.png" alt="NCBI nucleotide sequence search results" width="48%">
  <img src="docs/assets/screenshots/dna-sequence-analysis.png" alt="DNA sequence analysis with nucleotide distribution and variant display" width="48%">
</p>
<p align="center">
  <img src="docs/assets/screenshots/transcription-translation.png" alt="DNA transcription and protein translation output" width="48%">
  <img src="docs/assets/screenshots/molecular-docking-3d.png" alt="Molecular docking results showing 20 ranked poses" width="48%">
</p>
<p align="center">
  <img src="docs/assets/screenshots/docking-pose-3d.png" alt="Three-dimensional visualization of a selected molecular docking pose" width="78%">
</p>
<p align="center"><sub>Selected docking pose — 35 positioned atoms.</sub></p>

---

## Scientific capabilities

### DNA and RNA sequence analysis

- Retrieve nucleotide sequences from NCBI through Entrez and retain local records for reuse.
- Analyse DNA and RNA composition and sequence-level properties.
- Transcribe DNA to RNA and translate coding sequences into peptide sequences.
- Route inputs above 50,000 bases, or requests explicitly marked for asynchronous execution, through the dedicated analysis workflow.
- Preserve input and output hashes and execution provenance for supported asynchronous analyses.

### Variant and antimicrobial-resistance research

N3XORA provides traceable variant and research-target records and a deterministic bridge from an explicitly verified protein substitution to a variant protein sequence.

For bacterial antimicrobial-resistance work, AMRFinderPlus can report known genotypic determinants when the executable and reference database are available. A determinant hit is not an antibiogram, a clinical resistance probability or proof of phenotypic resistance. Phenotypic interpretation still requires appropriate laboratory susceptibility testing.

### Molecular docking and structural workflows

The docking workflow uses **AutoDock Vina** for empirical docking scores, **RDKit** for ligand descriptors and **Three.js** for interactive molecular visualization. Structure inputs and their provenance are retained in the research workflow.

N3XORA distinguishes experimental structures from predicted models, docking scores from measured binding affinities, Vina scoring from ASP pose-aggregation post-processing, and computational hypotheses from biological or clinical conclusions. A successful docking run is not evidence of therapeutic efficacy.

### Heuristic Stability Analysis (HSA)

HSA provides exploratory sequence-composition and environment-oriented indicators. It is a heuristic analysis layer, not a quantum simulation, molecular-dynamics engine or validated mutation predictor. Its outputs should be interpreted as descriptive research signals only.

### N3XORA-Sahel BioEvidence and PhytoEvidence

The Sahel research layer connects source and isolate records, variants, protein targets, structure provenance, pockets, docking runs and evidence-aware interpretation.

PhytoEvidence adds a versioned source registry and linked evidence domains: botanical identity and WCVP taxonomic resolution; plant–compound occurrence claims with references and human review; LC-MS/MS annotations and approved QC-RLSC sample signals; and existing experimental assay records linked through persisted identifiers.

These domains remain distinct. A taxonomic match does not identify a physical specimen; an occurrence record does not prove pharmacological activity; an assay projection does not independently validate a biological claim; and a docking score does not establish efficacy, safety or clinical relevance.

### LC-MS/MS workflow

The integrated LC-MS/MS domain currently includes:

| Phase | Scope | Status |
|---|---|---|
| 1G | Botanical provenance, samples, extractions, batches and LC-MS/MS artefacts | Integrated |
| 1H | mzML processing with OpenMS and spectral matching with matchms | Integrated |
| 1I | Batch QC validation and reproducible reports | Integrated |
| 1J | Injection alignment and QC-RLSC correction using pooled-QC samples | Integrated |
| 1K | External experimental qualification of phases 1G–1J | Conditional gate; not yet validated |

**Phase 1K is a validation gate, not a claim that an external experimental dataset has already been processed or qualified by N3XORA.** CI validates software behaviour; it does not establish experimental validity. See the [Phase 1K experimental qualification protocol](benchmarks/lcmsms/phase1k/README.md) for the K0 eligibility review and dataset-inventory procedure. From the repository root, the first read-only inventory command is:

~~~bash
python tools/lcmsms_dataset_inventory.py MTBLS13040
~~~

### Research workflow and provenance

Research workflows use explicit state transitions, auditable events and reproducible computational inputs. Human review steps remain distinct from computational tasks. Workflow records preserve references, parameters, hashes and execution metadata where supported.

### OBSERVE-AMR clinical observation profile

The versioned `observe_amr_sahel_v1` profile reuses the existing ResearchStudy, HFSM and independent Evidence Registry to capture pseudonymized clinical episodes, care-pathway events, pre-admission antimicrobial exposure, diagnostic decisions, specimen handling, culture results and phenotypic AST. Patient-level capture is gated by independently reviewed ethics, data-protection, clinical-protocol and site-capacity/authorization evidence. The initial profile is a feasibility and descriptive pilot; it does not claim national AMR prevalence or causal treatment effects. See [OBSERVE-AMR integration and validation boundaries](docs/research/OBSERVE-AMR.md).

---

## Architecture

N3XORA is a **modular Docker Compose application**, not a collection of independently deployed microservices.

~~~text
                         Browser
                            |
                            v
                     Nginx reverse proxy
                       /          \
                      v            v
              Static frontend   FastAPI API
                                   |
                                   v
                               PostgreSQL
                         records, provenance,
                         workflow state, outbox
                                   |
                      +------------+------------+
                      |                         |
                      v                         v
             Workflow dispatcher         Outbox dispatcher
                      |                         |
                      +------------+------------+
                                   |
                                   v
                              Redis broker
                                   |
                 +-----------------+-----------------+
                 |                 |                 |
                 v                 v                 v
           General worker    Analysis worker    LC-MS/MS worker
           docking /        sequence jobs      mzML / QC jobs
           research jobs
~~~

### Technology stack

| Layer | Main technologies |
|---|---|
| Web interface | HTML5, CSS3, JavaScript ES6, Three.js, Chart.js |
| API | FastAPI, Python 3.12 |
| Background processing | Celery |
| Task broker | Redis 7 |
| Persistence | PostgreSQL 16 |
| Reverse proxy | Nginx |
| Bioinformatics | Biopython, NCBI Entrez |
| Cheminformatics / docking | RDKit, AutoDock Vina |
| LC-MS/MS | OpenMS, matchms |
| AMR analysis | AMRFinderPlus (optional runtime dependency) |

---

## Quick start with Docker

### Prerequisites

- Docker Engine
- Docker Compose plugin

### 1. Prepare the environment

~~~bash
cp .env.example .env
~~~

Edit the environment file and set secure values for the database password and application secret. Configure <code>NCBI_EMAIL</code> for Entrez requests. Before starting the <code>full</code> profile, also set a non-empty Flower HTTP Basic credential, for example:

~~~bash
FLOWER_BASIC_AUTH=flower:replace-with-a-long-random-password
~~~

The <code>full</code> profile starts Flower, and Docker Compose rejects an empty <code>FLOWER_BASIC_AUTH</code> value. Keep the credential private and do not commit <code>.env</code>, API keys or private data.

### 2. Start the full stack

~~~bash
docker compose --profile full up --build -d
~~~

The default Compose profile starts the core application services. The <code>full</code> profile also starts the background workers, dispatchers and Flower task monitor required for the complete asynchronous workflows.

### 3. Open the application

| Service | Address |
|---|---|
| Web application | [http://localhost](http://localhost) |
| FastAPI / OpenAPI documentation | [http://localhost/docs](http://localhost/docs) |
| Celery Flower monitor | [http://localhost:5555](http://localhost:5555) |

Flower should be protected with the configured <code>FLOWER_BASIC_AUTH</code> credentials. PostgreSQL and Redis are exposed on host ports <code>5434</code> and <code>6381</code> respectively by the development Compose configuration.

### Optional isolated demo

The repository also provides an isolated demo profile:

~~~bash
make demo
~~~

See the [demo guide](docs/DEMO.md) for generated local credentials, the isolated Compose project and smoke-check behaviour.

### Resource-intensive structure prediction

The standard Docker setup does not install ColabFold. Its optional build profile requires substantially more memory and additional scientific dependencies and databases. It is not required to run the standard application.

---

## Documentation

- [Documentation index](docs/README.md)
- [N3XORA-Sahel BioEvidence runbook](docs/N3XORA_SAHEL_BIOEVIDENCE_RUNBOOK.md)
- [AMRFinderPlus setup](docs/AMRFINDERPLUS_SETUP.md)
- [PhytoEvidence source registry](docs/PHYTOEVIDENCE_PHASE1L_SOURCE_REGISTRY.md)
- [PhytoEvidence taxonomic resolution](docs/PHYTOEVIDENCE_PHASE1L_TAXONOMIC_RESOLUTION.md)
- [PhytoEvidence occurrence evidence](docs/PHYTOEVIDENCE_PHASE1L_OCCURRENCE_EVIDENCE.md)
- [PhytoEvidence integrated evidence view](docs/PHYTOEVIDENCE_PHASE1L_INTEGRATION.md)
- [PhytoEvidence experimental bioactivity linkage](docs/PHYTOEVIDENCE_PHASE1L_BIOACTIVITY_LINKAGE.md)
- [LC-MS/MS engine — Phase 1H](docs/LCMSMS_ENGINE_PHASE1H.md)
- [LC-MS/MS validation — Phase 1I](docs/LCMSMS_VALIDATION_PHASE1I.md)
- [LC-MS/MS alignment — Phase 1J](docs/LCMSMS_ALIGNMENT_PHASE1J.md)
- [LC-MS/MS experimental qualification — Phase 1K](benchmarks/lcmsms/phase1k/README.md)
- [Research workflow — Sahel Phase 1](docs/RESEARCH_WORKFLOW_SAHEL_PHASE1.md)
- [Strategic architecture audit](docs/STRATEGIC_ARCHITECTURE_AUDIT_PHASE0.md)
- [Release validation report](docs/RELEASE_VALIDATION_REPORT.md)

---

## Scientific integrity and limitations

N3XORA is research software. Its computed outputs are not, by themselves, experimental observations or clinical recommendations.

- Genotypic antimicrobial-resistance markers do not replace phenotypic antimicrobial susceptibility testing.
- Molecular docking scores are empirical computational estimates, not measured binding free energies.
- Predicted structures must not be described as experimental structures.
- HSA indicators are exploratory and are not validated mutation forecasts.
- Botanical identity, compound occurrence, instrument signals and bioactivity are separate evidence domains.
- Passing software tests demonstrates tested software behaviour, not experimental reproducibility or clinical efficacy.

Any biological, pharmacological or clinical conclusion requires appropriate independent evidence and experimental validation.

## Contributing

Contributions are welcome when they preserve security, reproducibility and scientific honesty. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Bug fixes and changes to scientific workflows should include regression tests. CI must pass before merge, and the repository's review protocol applies.

## License and citation

N3XORA is distributed under the [Apache License 2.0](LICENSE).

For citation metadata and the archived release record, see [CITATION.cff](CITATION.cff) and the [Zenodo record](https://doi.org/10.5281/zenodo.23950814).
