# Changelog

Entries describe repository changes and do not imply experimental or clinical validation.

## Unreleased

### Changed
- RNA secondary-structure prediction now runs locally through ViennaRNA
  (`RNAfold` for sequences up to 800 nt, `RNALfold` with a 150 nt window above
  that) instead of calling Tamarind RNA-FM. No API key and no network access are
  used; the backend image installs `vienna-rna` and the submission endpoint
  fails closed with a 503 if the binary is missing.
- Each RNA job stores a replayable JSON artifact: engine and version, mode,
  temperature, local span, input SHA-256, dot-bracket structure, MFE, and in
  global mode the ensemble free energy, centroid structure and ensemble
  diversity. See `docs/RNA_SECONDARY_STRUCTURE.md`.

### Documentation and developer experience
- Replace the mixed-language repository overview with an English README covering platform scope, architecture, setup and scientific limitations.
- Add named documentation assets while preserving frontend runtime assets and legacy release-manifest paths.
- Update the documentation index and legacy GitHub README pointer to prevent divergent descriptions and broken image links.
- Replace misleading legacy QSA/FASTA screenshots in the README preview with a verified DNA sequence-analysis capture, and link the Phase 1K qualification protocol directly.

### Added
- Demo profile: `make demo` builds and starts `api`, `db`, `redis` and `nginx`
  from `.env.demo`, waits for `/health`, then runs `backend/scripts/demo_seed.py`,
  which creates the demo account through the public API and verifies that the
  reference data is loaded. See `docs/DEMO.md`.
- `demo-smoke.yml` GitHub Actions workflow: builds the demo stack, polls
  `/health` through nginx, runs the preparation pass twice (idempotency), checks
  `/`, `/docs`, `/openapi.json` and the ligand endpoint, then tears the stack down.
- `docker-compose.demo.yml` overlay with a dedicated Compose project and isolated
  `storage-demo/` bind mount. Per-machine PostgreSQL/JWT/demo-user credentials are
  generated with mode 0600 in ignored `.env.demo.local`, never committed.

### Changed
- `docker-compose.yml`: the Celery workers, the outbox and
  scientific-workflow dispatchers and Flower now sit behind the `full` profile.
  A bare `docker compose up -d` starts the four core services; use
  `docker compose --profile full up -d` (or `make up-full`) for workers and
  dispatchers. The demo project and its data volume are isolated from development.

### Security
- Replace vulnerable python-jose usage with PyJWT and restrict JWT verification to HS256 with required exp and sub claims.
- Update Biopython to 1.88 and keep Entrez/XML handling under regression testing.
- Keep TLS verification enabled for ESM Atlas requests; fall back to Tamarind when TLS validation fails.
- Disable the deprecated NVIDIA ESMFold endpoint by default.

### Research workflow orchestration
- Unify ResearchStudy lifecycle transitions with the shared scientific HFSM policy and optimistic state-version checks.
- Create state-only Research lifecycle runs (zero Celery DAG steps), so human approvals remain synchronous and are never misrepresented as background computation.
- Preserve the legacy ResearchWorkflowEvent timeline; lazily import pre-existing event history into ScientificWorkflowEvent with source IDs/timestamps and sealed lineage manifests.
- Keep ResearchStudy.status as a backwards-compatible projection while the generic HFSM run becomes the authoritative transition/audit state.

### Research governance
- Add Phase 1L-inspired independent review to ResearchEvidence, with creator/reviewer attribution, active-administrator checks, self-review rejection, and database constraints.
- Keep contributor-declared evidence status separate from qualified status; documented/experimental claims remain unqualified until an independent reviewer accepts them.
- Require independent active-administrator decisions for Research study data approval and computational completion, retaining the legacy study FSM and audit timeline.

### Bioinformatics
- Expose `input_manifest_integrity` from the asynchronous sequence-status endpoint as a backwards-compatible alias, distinguishing verified, legacy-unsealed, invalid and absent manifests; add regression coverage for all four states.
- Route sequence analyses above 50,000 bases through the transactional outbox and a dedicated single-concurrency Celery analysis worker; persist source sequence records and enqueue only database identifiers rather than raw sequence payloads.
- Make the asynchronous sequence worker reuse the canonical chunking and frame-carry implementation and persist a versioned SHA-256 scientific analysis manifest with input/output hashes, exact parameters and Celery execution metadata.
- Add a persisted AfriBio-Core pairwise alignment workflow with allow-listed Celery/Research workflow steps, persisted query/reference records, output validation and a sealed scientific provenance manifest; expose source record identifiers/hashes and the analysis provenance through the workflow status endpoint.
- Correct AfriBio-Core Smith-Waterman-Gotoh affine-gap initialization and state-aware traceback; use rolling score rows, compact traceback storage and a pre-allocation cell budget to prevent unbounded quadratic memory use.
- Preserve supported IUPAC nucleotide/protein ambiguity symbols in pairwise alignment and reject unsupported symbols rather than silently deleting them.
- Preserve N bases in sequence statistics, exclude them from the called-base GC denominator, and reject unsupported input symbols explicitly.
- Carry incomplete codons across synchronous analysis fragments so the three translated reading frames remain continuous over the original sequence; stop silently stripping invalid bases or truncating incomplete codons in the direct DNA translation endpoint.
- Complete Phase 1L-E: extend the read-only PhytoEvidence view with owner-scoped assay dossiers linked through persisted primary/secondary candidate IDs, selected measurement provenance, endpoints, stored 4PL/bootstrap intervals, bounded dose summaries and fitted curves; require an active independent administrator for assay acceptance. No new table or migration is introduced, and the projection does not infer pharmacological or clinical efficacy.
- Add a read-only Phase 1L-D evidence projection joining WCVP taxonomy, botanical occurrence claims, MSI annotations and approved QC-RLSC sample signals; enforce study ownership and preserve signal/concentration and bioactivity distinctions.
- Require active, independent administrator review for workflows that gate QC-RLSC signals; block workflow-owner self-approval in the API and transition service, and withhold signals unless the recorded approval actor remains an active administrator.
- Require an accepted WCVP resolution on the same specimen before physical identification can be marked verified; retain independent curator, method, identifier and voucher/herbarium gates.
- Use the embedded GBIF v2 `acceptedUsage` record for synonyms; do not treat the external-ID lookup endpoint as a taxon record endpoint or promote identifier-only matches.
- Normalize documented nested GBIF Species Match v2 payloads (`usage`, `classification`, `diagnostics`) and retain flat-payload compatibility; bind specimen occurrence evidence to the exact accepted WCVP identifier.
- Add a versioned, licence-aware PhytoEvidence source registry and authenticated read-only API; keep Phase 1K LC-MS/MS qualification separate and disable automatic external dataset imports.
- Add WCVP v16 name-resolution proposals through GBIF ChecklistBank v2, with explicit checklist selection, synonym/accepted-name preservation, response hashes and mandatory human review; keep specimen identification and plant–compound occurrence as separate gates.
- Add auditable plant-compound occurrence evidence linked to WCVP resolutions, botanical specimens, plant samples, extraction batches, fractions and accepted MSI level-1 LC-MS/MS annotations; require independent human review before marking occurrence verified.
- Add durable creator/reviewer user attribution for WCVP taxonomic resolutions, reject self-review in both service logic and PostgreSQL, and preserve legacy reviewer labels through migration 016.
- Add the Tamarind ESMFold provider to structure resolution and an RNA-FM secondary-structure workflow via Tamarind.
- Distinguish confidence values for predicted models from experimental B-factors.
- Strengthen AMRFinderPlus FASTA validation, taxonomic-group selection, engine/database readiness and provenance reporting.
- Simplify study creation using versioned profiles and optional advanced metadata.

### Developer experience
- Add AMRFinderPlus setup guidance, contribution instructions and a security policy.
- Add CI checks for RNA-FM/AMRFinderPlus, JavaScript syntax, Docker image build and Compose configuration.
- Move Nginx test configurations and the manual RCSB API diagnostic out of the repository root.
- Integrate Phase 10 benchmark execution into the main Compose file through the benchmark profile.
