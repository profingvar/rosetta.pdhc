# Changed Files — rosetta.pdhc

- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/readme.md
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/progress.md
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/newtask.txt
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/changed_files.md
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/requirements.txt
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/docker-compose.yml
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/.env
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/.env.example
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/.gitignore
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/start.sh
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/__init__.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/auth.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/models/__init__.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/services/gateway_client.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/services/fhir_converter.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/services/openehr_converter.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/services/omop_converter.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/routes/views.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/routes/api.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/routes/auth.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/templates/base.html
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/templates/landing.html
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/templates/patient.html
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/static/css/pdhc.css
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/tests/test_scaffold.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/tests/test_gateway_client.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/tests/test_converters.py
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/auth.py (Ticket #54 — before_request loader redirects to `{SSO_BASE_URL}/change-password` when freshly validated blob has `must_change_password=True`, gated after `session["access_blob"]=blob` and before `has_analysis_access`. Public paths short-circuit via `_public_path`. Deployed to `/usr/local/www/rosetta.pdhc/current/app/auth.py`; backup `.bak-2026-04-15T18-48-32Z` on server. `flask run` master restarted (old pid 1459 → new pid 78915) via `app/.venv/bin/flask run --host 127.0.0.1 --port 9092`; `https://rosetta.pdhc.se/healthz` returns 200. Note: rosetta still runs the Flask debug server, not gunicorn — Rule 16 drift that predates this ticket.)
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/migrations/versions/b7f2a1c3d901_add_measurement_source_url.py (Ticket #66 2026-04-16 — migration ALTERed `omop_measurement` (singular) but the model's `__tablename__` is `omop_measurements` (plural), which is what `ad445ccc0480_initial_schema.py` creates. Renamed all three references in the file (docstring + upgrade + downgrade) to plural. Chain now runs clean on fresh pgdata.)
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/start.sh (Ticket #66 2026-04-16 — removed 9091 from the port-kill list; 9091 is the docker port-forward for Postgres, killing it nukes the colima docker socket tunnel and requires `colima restart` to recover. App-port kill list is now 9090 9092 9093 only.)
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/__init__.py (2026-04-16: ticket #70 — /healthz adds Access-Control-Allow-Origin https://www.pdhc.se + Methods GET + Vary: Origin so services.html can use mode:'cors')
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/__init__.py (2026-04-16: ticket #72 / CLAUDE.md §10 — replaced bare `{status:"ok"}` payload with real `SELECT 1` DB probe. Returns canonical `{status, service, database, auth_mode}` with HTTP 503 when the DB is unavailable; Cache-Control: no-store added. Deployed + SIGHUP'd master pid 7827; verified `curl https://rosetta.pdhc.se/healthz` returns `{"auth_mode":"sso","database":"connected","service":"rosetta.pdhc","status":"ok"}`. Server backup at `/tmp/rosetta_init.server.bak.20260416T201437Z.py`.)
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/app/tests/test_scaffold.py (2026-04-16: ticket #72 — added assertions for `service == "rosetta.pdhc"` and `database in ("connected","unavailable")`. Passed via local pytest.)

## 2026-07-06 — M0 #417: adopt affiliations[] Zone-1 scope + session_phases
- app/auth.py — _scope_org_guids() (affiliations[].care_unit_guid, dual-read
  fallback to organization_ids) used by _blob_to_user.org_ids; _phases()
  (session_phases w/ effective_phases fallback) used by has_analysis_access.
- app/tests/test_reform_scope.py — NEW, 8 tests.

| 2026-07-12 | docs/user_manual.md, docs/technical.md (new) | Authored layman manual + technical spec (#452); published on www.pdhc.se/documentation.html via build_documentation.py. |

## 2026-07-23 — #502 openEHR vitals template (rollup #511)
scripts/probe_openehr.sh            (added 2026-07-22, #508 generic REST probe)
templates/README.md                 (new — template workspace + authoring workflow)
templates/pdhc_vitals.v1.opt        (new — vitals OPT, derived from vital_signs_poc)
templates/pdhc_vitals.v1.spec.md    (new — modelling spec + FLAT paths + concept binding)
templates/reference/vital_signs_poc.opt             (new — proven sandbox exemplar)
templates/reference/vital_signs_poc.webtemplate.json(new — FLAT path contract source)
templates/pdhc_vitals.v1.webtemplate.json (new — frozen FLAT contract from cdr1, root pdhc_vital_signs)
templates/samples/pdhc_vitals_roundtrip.flat.json (new — FLAT composition, round-trip proven on cdr1)
scripts/sandbox_roundtrip.py (new — #507 round-trip harness: create EHR->POST FLAT->AQL assert)
templates/pdhc_concept_map.json (new — #503 concept_guid->FLAT binding map, real plan.pdhc GUIDs)
app/services/concept_map.py (new — #503 map loader/resolver, loud-fail on unmapped)
app/tests/test_concept_map.py (new — #503 unit tests)
app/services/flat_emitter.py (new — #504 FLAT emitter: canonical obs -> FLAT composition, multi-value, UCUM from map, loud-fail)
app/tests/test_flat_emitter.py (new — #504 tests; anchor asserts emitted == proven round-trip sample)
app/models/__init__.py (edit — OpenEhrRepresentation: +template_id, observation_cache_guid nullable, #504)
app/services/openehr_converter.py (edit — convert_patient_openehr now emits FLAT via flat_emitter; old nested builder deprecated for #509)
app/routes/api.py (edit — /patient/<guid>/openehr returns format=flat + template_id per composition)
app/migrations/versions/c8a1d2e3f4a5_openehr_flat_template_id.py (new — add template_id, null observation_cache_guid)
app/tests/test_converters.py (edit — openEHR tests updated to FLAT + mapped concepts + BP grouping + unmapped-skip)

## 2026-07-31 — #523 openEHR-realisability check
- app/services/realisability.py — NEW. Per-concept realisable/pending/unmapped + rollup over concept_map (#503). Pure, no DB/patient data.
- app/services/concept_map.py — EDIT. pending_binding() exposes gaps.pending_template_extension (#502) for a richer "pending" status.
- app/routes/api.py — EDIT. POST /api/v1/openehr/realisable (service-key guarded via ROSETTA_SERVICE_KEY; accepts concept_guids or plandef shape).
- app/auth.py — EDIT. /api/v1/openehr/realisable is a public path (view enforces the service key).
- app/__init__.py — EDIT. ROSETTA_SERVICE_KEY config.
- app/tests/test_realisability.py — NEW. 8 tests (service + endpoint + service-key).

## 2026-07-31 — commit rosetta prod infra to git (was server-only)
- docker-compose.yml — REWRITE to the real containerized prod compose (app+db services, loopback binds), with the app DATABASE_URL password scrubbed to ${DB_USER}/${DB_PASSWORD}/${DB_NAME} interpolation (real values in gitignored .env). Was the stale db-only bare-metal version.
- Dockerfile — NEW. The actual prod image build (python:3.12-slim, gunicorn app:create_app()). Was server-only, absent from git.
- .dockerignore — NEW. Matches prod (excludes .env, venv, logs, tests, .git).

## 2026-08-01 — #502 registry prep + #524 template synthesiser
- templates/pdhc_concept_map.json — EDIT (#502). 61 per-template PENDING archetype bindings (anthropometry/laboratory/diagnoses/medications/care_events/lung_function) keyed by real prod GUIDs + target_template; UCUM bridge grown to 18 rows. flat_path filled once each .opt is authored.
- app/services/template_synthesiser.py — NEW (#524). synthesise(concept_guids) -> template manifest (ready/partial/to_author + archetypes + unmapped). Pure over concept_map.
- app/routes/api.py — EDIT (#524). POST /api/v1/openehr/template-spec (service-key guarded) + shared _service_key_ok/_concept_guids_from_body helpers (realisable refactored onto them).
- app/auth.py — EDIT. template-spec added to public paths (view enforces service key).
- app/tests/test_template_synthesiser.py — NEW. 7 tests (service + endpoint).
- docs/openehr_template_plan_502.md — the #502 modelling plan (committed 3346e29).

## 2026-08-01 — #501 re-source rosetta ingest onto the canonical observation
- app/services/gateway_client.py — EDIT (#501). normalise() prefers the canonical-observation extension (typed value/unit/response_type) over the lossy FHIR valueQuantity; categorical/boolean no longer coerced into a number (Float column gets numeric only; typed value survives in raw). Legacy resources fall back to valueQuantity.
- app/tests/test_gateway_client_canonical.py — NEW. 4 tests (canonical wins, categorical/boolean not coerced, legacy fallback).

## 2026-08-01 — #510 OMOP concept-id fix + #505 openEHR EHR identity
- app/services/omop_converter.py — EDIT (#510). measurement_concept_id / unit_concept_id / measurement_source_concept_id now "0" (OMOP-unmapped) instead of a PDHC GUID / UCUM string; raw values stay in *_source_value / source_url.
- app/models/__init__.py — EDIT (#505). PatientEhr(patient_guid unique, ehr_id, namespace) — String(36) guids for sqlite portability.
- app/migrations/versions/d9e0f1a2b3c4_patient_ehr_identity.py — NEW (#505). patient_ehr table; down_revision c8a1d2e3f4a5.
- app/services/openehr_identity.py — NEW (#505). subject_external_ref() (urn:pdhc:patient-guid, configurable) + get_ehr_id + resolve_or_create_ehr (creator injectable; live create depends on #506).
- app/__init__.py — EDIT (#505). OPENEHR_SUBJECT_NAMESPACE config.
- app/tests/test_openehr_identity.py — NEW (4 tests). app/tests/test_converters.py — +concept-id=0 assertions.

## 2026-08-01 — #507 AQL round-trip harness: CI-runnable + pulse + cleanup
- scripts/sandbox_roundtrip.py — REFACTOR (#507). run_roundtrip() importable (returns results/fails/ehr); AQL now reads back pulse.v2 too (rate 72 + /min) alongside temp + BP; opt-in best-effort EHR cleanup (OEHR_CLEANUP=1); CLI preserved.
- app/tests/test_sandbox_roundtrip.py — NEW. Live round-trip test SKIPPED without OEHR_USER/OEHR_PASS (CI-safe); offline guards that the sample + assertions keep covering temp+BP+pulse magnitude AND unit.

## 2026-08-02 — #506 openEHR delivery client (transport-agnostic + ASHA)
- app/services/openehr_transports.py — NEW. Transport seam: AshaTransport (form-login/create-EHR/upload-composition, reuses #507 flow), SpecRestTransport stub, build_transport() factory.
- app/services/openehr_delivery.py — NEW. Delivery machinery: deliver() (flag gate + #505 EHR resolve-or-create wiring + dedup + delivery-log), process_pending() (retry w/ exponential backoff, MAX_ATTEMPTS=5), rejection captured as failed row (last_error/last_status), not raised.
- app/models/__init__.py — EDIT. OpenEhrDelivery model (openehr_delivery table): status/ehr_id/composition_id/attempt_count/last_error/last_status/payload/dedup_key(unique).
- app/migrations/versions/e0a1b2c3d4e5_openehr_delivery.py — NEW. Creates openehr_delivery (down_revision d9e0f1a2b3c4; linear).
- app/__init__.py — EDIT. Config: OPENEHR_DELIVERY_ENABLED (default OFF), OPENEHR_DELIVERY_TRANSPORT, OEHR_BASE/USER/PASS/INSTANCE/TOKEN.
- .env.example — EDIT. Documented the delivery block (flag OFF by default; asha transport; sandbox base/instance; operator-held creds).
- app/tests/test_openehr_delivery.py — NEW (12 tests). Flag gate, identity wiring, dedup, rejection-capture, retry/backoff, transport factory, ASHA classifier. Full suite 90 passed / 1 skipped (live).
- rosetta.pdhc/docs/technical.md (Port Allocation section)
- templates/pdhc_concept_map.json (bind spo2 2f15ae94 → pulse_oximetry DV_PROPORTION; clear stale "no oxygen-saturation concept" gap — plan.pdhc now has spo2 from the asthma build)
- templates/pdhc_vitals.v1.spec.md (mark SpO₂ gap resolved)
- app/tests/test_flat_emitter.py (+ spo2 DV_PROPORTION |numerator test; suite 91 passed)

## 2026-08-22 — #502/#569: FLAT↔.opt field-mapping draft (pre-modelling)
- docs/openehr_flat_opt_field_map_502.md — NEW. Field-level bridge between the 3 pending .opt templates (anthropometry/lung_function/laboratory) and the FLAT (simSDT) keys the emitter must produce. Spells out the two REQUIRED code deltas (single-template registry → per-template `templates` map; emitter grouping key +=template_id and a `repeating_analyte` mode for labs), per-concept target FLAT paths + UCUM, the laboratory repeating-analyte cluster pattern, worked FLAT examples per template, 5 open modelling decisions (D-A1 self-reported weight, D-LF1 FEV1 leaf-vs-cluster, D-L1 analyte terminology, D-L2 counts, D-L3 panel-vs-per-analyte), and a coder checklist.
- templates/pdhc_concept_map.json — enriched gaps.pending_template_extension with DRAFT machine-readable bindings: 6 fixed_quantity (anthropometry×5 + FEV1) get binding_kind+target_flat_path+target_time_path+value_kind; 27 laboratory entries get binding_kind=repeating_analyte+analyte_cluster_path+analyte_terminology. NOT read by resolve() (live path untouched, 5 concepts). Suite 91 passed / 1 skipped.

## 2026-10-01 — ticket merge #680 + #681 -> #728 (bookkeeping only)
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/newtask.txt — current focus repointed from the dead ticket numbers (#502/#569, recreated as #680/#681) to the merged #728. No scope change.
- /Users/martiningvar/T7_sidewinder/rosetta.pdhc/progress.md — recorded the merge and the two corrections it carried: #680's "hardcodes one archetype / zero .opt" premise is dead (#504 + pdhc_vitals.v1.opt), and #681's "the CODE side is READY" is false (the two §2 deltas are still outstanding). Also that the pending map now spans six templates, not three. No source touched.
- 2026-10-13 app/__init__.py — #816: SESSION_COOKIE_SECURE/HTTPONLY/SAMESITE

## 2026-10-15 — #708 sibling smoke, and the banner it found lying
- deploy/smoke_siblings.py                      (NEW: 10 read-only checks against sso, ips, gateway)
- app/routes/views.py                           (a refresh where EVERY org failed no longer flashes "Refresh ok")
- app/tests/test_refresh_reports_failure.py     (NEW)

## 2026-11-17 — #728 generated OPT: pdhc_anthropometry.v1 + the generator (uncommitted)
- scripts/build_opt.py                                  (NEW: OPT 1.4 generator from vendored CKM archetypes; regenerates pdhc_vitals.v1.opt byte-for-byte)
- templates/src/pdhc_vitals.v1.json                     (NEW: vitals source definition — the regeneration control)
- templates/src/pdhc_anthropometry.v1.json              (NEW: anthropometry source definition)
- templates/src/archetypes/*.xml, *.adl, PROVENANCE.json (NEW: 9 CKM archetypes, cid/revision/asset-version/sha256)
- templates/src/xsd/**/*.xsd, PROVENANCE.json           (NEW: openEHR ITS-XML OPT 1.4 schemas, unmodified)
- templates/pdhc_anthropometry.v1.opt                   (NEW, GENERATED — not yet uploaded)
- templates/pdhc_anthropometry.v1.expected_paths.json   (NEW, DRAFT predicted FLAT paths)
- app/tests/test_build_opt.py                           (NEW: 21 tests)

## 2026-11-17 — #728 follow-up: pdhc_lung_function.v1 + pdhc_laboratory.v1 generated (uncommitted)
- scripts/build_opt.py                                   (codes/occurrences/allow_coded_text constraints, slot filling, units on an unconstrained ELEMENT, predict_web_template())
- templates/src/pdhc_lung_function.v1.json, templates/src/pdhc_laboratory.v1.json (NEW sources)
- templates/src/archetypes/: spirometry_result.v2, laboratory_test_result.v1, laboratory_test_analyte.v1 (.xml/.adl) + PROVENANCE.json (3 entries, selection_notes)
- templates/pdhc_lung_function.v1.opt, templates/pdhc_laboratory.v1.opt (NEW, GENERATED — not uploaded)
- templates/pdhc_lung_function.v1.expected_paths.json, templates/pdhc_laboratory.v1.expected_paths.json (NEW, DRAFT)
- templates/samples/pdhc_lung_function.v1_candidate.flat.json, templates/samples/pdhc_laboratory.v1_candidate.flat.json (NEW, for ASHA Verify)
- app/tests/test_build_opt.py                            (+20 tests; nested-root-aware at-code check)

## 2026-11-19 — #728 milestone 2
- scripts/build_opt.py (single-attribute alternatives may be narrowed)
- app/services/concept_map.py, app/services/flat_emitter.py, app/services/realisability.py, app/services/template_synthesiser.py
- templates/pdhc_concept_map.json; templates/src/pdhc_{diagnoses,medications,care_events}.v1.json
- templates/pdhc_{diagnoses,medications,care_events}.v1.opt and .sandbox_paths.txt
- templates/src/archetypes/: problem_diagnosis.v1, medication_summary.v1, procedure.v1, service.v1 (.xml/.adl), PROVENANCE.json
- templates/samples/: pdhc_{diagnoses,medications,care_events}_valid.flat.json; pdhc_laboratory_full_panel_valid.flat.json (+CGM)
- app/tests/test_728_milestone2.py (new); test_realisability.py, test_template_synthesiser.py, test_concept_map.py, test_flat_emitter.py

## 2026-11-21 — #1018 (epic #1015) EPS_* first, IPS_* as deprecated fallback
- app/eps_env.py (NEW) — the one helper every IPS_* read goes through
- app/__init__.py — IPS_BASE_URL config key filled by eps_env("BASE_URL")
- app/services/analysis_consent.py — env fallback via eps_env; error names EPS_BASE_URL
- app/tests/test_eps_env.py (NEW, 10 tests)
- .env.example, docs/technical.md — EPS_BASE_URL=https://eps.pdhc.se; IPS_BASE_URL marked deprecated
- deploy/smoke_siblings.py — messages name EPS_BASE_URL

## 2026-11-26 — #1058 disclosures (BALP AuditEvent) to record.pdhc
- app/services/disclosure.py (NEW) — BALP constants, AuditEvent builder, outbox, sender, CLI send-disclosures
- app/services/openehr_delivery.py — outbox row in the delivered commit, send after commit
- app/models/__init__.py — DisclosureOutbox
- app/migrations/versions/f1a2b3c4d5e6_disclosure_outbox.py (NEW)
- app/__init__.py — RECORD_BASE_URL / RECORD_DISCLOSURE_KEY config, CLI registered
- app/tests/test_disclosure_1058.py (NEW, 19 tests; record's validation rules)
- .env.example — RECORD_BASE_URL, RECORD_DISCLOSURE_KEY
- progress.md, changed_files.md

- 2026-12-04 #1028 (phase 4 of #1015): eps_env reads EPS_* only - the IPS_* fallback is removed; tests flipped to "the old name is never read"; .env.example note

- 2026-12-30 T-0019: app/services/gateway_client.py, app/tests/test_clinical_note_t0019.py (new) - a Clinical Note (free text) is never cached or re-represented here
