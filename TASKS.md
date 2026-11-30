# SlothOS — Task Tracking

Status definitions:
- `TODO`: Not started.
- `IN PROGRESS`: Currently being worked on.
- `BLOCKED`: Blocked by an unresolved dependency, missing tool, or external requirement.
- `DONE`: Fully implemented and verified.

---

## Milestone 1: Foundation & Environment Audit

- [x] **[DONE] Environment & Hardware Inspection**
  - Verified Node.js v24.11.0, npm 11.6.1, Python 3.13.11, pip 25.3.
  - Verified macOS Darwin arm64 on Apple M4 (10 cores, 16 GB unified RAM).
  - Verified Git initialization.
  - Verified Ollama status (`ollama` CLI not found on system path).

- [x] **[DONE] Core Documentation**
  - Created `PROJECT_PLAN.md` with vision, creative direction, architecture, milestones, and acceptance criteria.
  - Created `TASKS.md` with milestone tracking.
  - Created `README.md` with setup guides, privacy principles, and limitations.

- [x] **[DONE] Minimal Runnable Backend (FastAPI)**
  - Initialized Python virtual environment (`backend/.venv`).
  - Implemented `backend/main.py` with `/` root and `/api/health` endpoints.
  - Implemented real inference engine detection (shutil.which('ollama')) without fabricating results.
  - Added test suite `backend/test_health.py` and verified all tests pass (HTTP 200).

- [x] **[DONE] Minimal Runnable Frontend (React + Vite + TypeScript)**
  - Scaffolded `frontend` using React + TypeScript + Vite.
  - Implemented dark aesthetic design system in `frontend/src/index.css`.
  - Implemented 4-tab shell (`Overview`, `Inbox`, `Tasks`, `Settings`) in `frontend/src/App.tsx`.
  - Added live backend health probe and accurate local engine status indicator.
  - Verified TypeScript and Vite production build (`npm run build` exits 0).

- [x] **[DONE] Local Inference Runtime Setup**
  - Ollama runtime verified at `/usr/local/bin/ollama` listening on `http://localhost:11434`.
  - Verified local open-weight model `gemma2:2b` (2.6B parameters, Q4_0 quantization, 8192 context window).

---

## Milestone 2: Local Gemma Integration & Document Ingestion

- [x] **[DONE] Local Inference Service Layer**
  - Asynchronous client `backend/ollama_client.py` communicating via HTTP with Ollama.
  - Safe error handling: `OllamaConnectionError`, `OllamaModelNotFoundError`, `OllamaTimeoutError`.
  - Honest live status endpoints: `GET /api/health` and `GET /api/model/status`.
  - Bounded inference test endpoint: `POST /api/model/test` with Pydantic input validation (max 2000 chars, non-blank validator).
  - Bounded timeout (60s) and deterministic temperature setting (0.2).
  - Verified evaluation rate: ~55 tokens/sec on Apple M4.

- [x] **[DONE] Frontend Local AI Testing & Model Status**
  - Live status indicators in header and overview card (showing model name, parameter size, quantization).
  - Interactive test UI for sending test prompts to `gemma2:2b`.
  - Real-time display of response, total latency (ms), token counts, and token generation speed.
  - Actionable error banners with setup instructions when Ollama is offline or model is missing.
  - Verified production build (`npm run build`).

- [x] **[DONE] Comprehensive Automated Test Suites**
  - `backend/test_backend.py`: 12 automated unit tests using mocks (covering success, 422 empty prompt, 422 whitespace prompt, 422 max length, 503 offline daemon, 404 missing model, 504 timeout, and graceful health degradation).
  - `backend/test_health.py`: Live smoke tests for root, health, and model status.
  - `backend/test_real_gemma.py`: Live integration test executing genuine inference through FastAPI against running `gemma2:2b` (0.6s roundtrip).

- [x] **[DONE] Real Document Ingestion & Storage Pipeline (Milestone 3)**
  - File upload endpoint `POST /api/documents/upload` in FastAPI supporting PDF and plain-text.
  - Streaming chunk size validation enforcing 10 MB limit (HTTP 413).
  - Pure-Python `pypdf` text extraction extracting page counts and text per page.
  - Safe local disk storage using internal UUID identifiers (`documents/<uuid>.<ext>`).
  - SHA-256 deduplication preventing duplicate records with HTTP 409 Conflict.
  - Local SQLite persistence in `slothos.db` storing document metadata and extracted text.
  - Document listing (`GET /api/documents`), detail retrieval (`GET /api/documents/{id}`), and deletion (`DELETE /api/documents/{id}`).
  - Privacy preservation: health and status endpoints never expose document data.

- [x] **[DONE] Frontend Inbox Tab & Document Management**
  - Drag-and-drop document upload zone with visual dragging feedback.
  - Native file picker with MIME / file-type filtering.
  - Ingestion progress feedback and error banners for duplicates, corrupt files, and size limits.
  - Document library listing with file type icons, size, pages, character count, and timestamps.
  - Document detail modal previewing full extracted plain text and truncated SHA-256 hash.
  - Deletion workflow with user confirmation and automatic list refresh.
  - Verified production build (`npm run build`).

- [x] **[DONE] Automated Test Suite for Document Ingestion**
  - `backend/test_documents.py`: 11 automated unit tests using isolated temporary databases and folders.
  - Covers: valid text upload, valid PDF upload, empty file (400), invalid MIME/extension (415), corrupt PDF (400), duplicate detection (409), size limit (413), listing without leakage, detail retrieval, deletion and disk removal, and health privacy isolation.

---

## Milestone 4: Evidence-Backed Task Extraction

- [x] **[DONE] Structured Gemma Extraction Pipeline**
  - Prompt framing untrusted document text inside `<document_content>` tags to prevent injection.
  - Strict JSON schema validation (`ExtractedPlanSchema`, `ExtractedTaskSchema`).
  - Verbatim evidence quote verification against original document text (`verify_evidence`).
  - Date ambiguity validation (`check_date_ambiguity`) flagging missing years or relative dates without hallucinating dates.
  - Duplicate task prevention on repeated extraction runs.
  - SQLite persistence in `extractions` and `tasks` tables.

- [x] **[DONE] Task Management API & Daily Briefing**
  - Extraction endpoint: `POST /api/documents/{id}/extract`
  - Latest extraction endpoint: `GET /api/documents/{id}/extractions/latest`
  - Task endpoints: `GET /api/tasks`, `POST /api/tasks`, `GET /api/tasks/{id}`, `PATCH /api/tasks/{id}`
  - State transitions: `POST /api/tasks/{id}/confirm`, `/complete`, `/dismiss`, `DELETE /api/tasks/{id}`
  - Daily briefing endpoint: `GET /api/briefing` synthesizing real pending tasks into headline and stats.

- [x] **[DONE] Frontend Tasks Tab & Document Extraction Trigger**
  - "⚡ Extract Actions with Gemma" button inside Document detail modal with progress feedback and summary banner.
  - Full-featured Tasks tab displaying task title, priority badge, status, deadline, amount, and source document.
  - Evidence display showing verified quote tag or unsupported claim warning.
  - Interactive actions: Confirm, Edit, Complete, Dismiss, Delete.
  - Edit Task modal and Add Manual Task modal.
  - Real daily briefing rendered on Overview tab with pending tasks, high-priority count, and total pending amount.
  - Verified production build (`npm run build`).

- [x] **[DONE] Automated Test Suite**
  - `backend/test_tasks.py`: 9 automated tests covering valid extraction, unsupported claim detection, ambiguous dates, duplicate task prevention, malformed JSON handling, model unavailable 503, task lifecycle, and briefing synthesis.

---

## Milestone 4.1: Image Uploads & Local OCR

- [x] **[DONE] Multi-Format Image Ingestion & Validation**
  - Added support for JPEG / JPG, PNG, and WebP uploads alongside existing PDF and TXT.
  - Dual validation of file extensions and actual file content/magic-byte signatures (`%PDF-`, `\x89PNG`, `\xff\xd8\xff`, `RIFF...WEBP`).
  - Rejection of disguised files (e.g. text or binaries with image extensions).
  - Decompression bomb defense and dimension constraints via Pillow (`MAX_IMAGE_PIXELS = 25M`, `MAX_DIMENSION = 10,000`).
  - Auto-transposition of smartphone EXIF orientation before OCR.

- [x] **[DONE] Strictly Local On-Device OCR**
  - High-performance Apple Silicon Native Vision OCR via compiled Swift binary (`backend/bin/vision_ocr` leveraging `VNRecognizeTextRequest` on Apple Neural Engine).
  - Tesseract OCR via `pytesseract` for cross-platform fallback.
  - Zero cloud APIs, remote vision requests, or external data transmission.
  - Graceful handling of low-contrast or empty text images without crashing or fabricating facts.
  - Transparent OCR status endpoint: `GET /api/ocr/status`.

- [x] **[DONE] Task Extraction & Evidence Attribution Integration**
  - Local Gemma 2 action extraction runs seamlessly on image OCR text.
  - Evidence quote verification against OCR text with transparent labeling.
  - Clear distinction between original text and OCR-extracted text (OCR disclaimer in UI).

- [x] **[DONE] Frontend Upload & Preview Experience**
  - Multi-file selection and drag-and-drop for PDF, TXT, JPG, PNG, and WebP.
  - File input `multiple` support with progressive status reporting.
  - Document library thumbnail rendering and `doc-type-img` badge styling.
  - Document modal image viewer with raw file preview endpoint (`GET /api/documents/{id}/file`) and full-resolution link.
  - OCR notice banner informing users of on-device processing and advising review.

- [x] **[DONE] Automated Test Suite & Regression Verification**
  - `backend/test_images.py`: 11 tests covering JPG, PNG, WebP uploads, PDF/TXT regressions, misleading extensions, oversized files, corrupt images, duplicates, file previews, and task extraction.
  - Total 43 backend tests passing with 0 errors.
  - Verified frontend build (`tsc -b && vite build`).

---

## Critical Bug Fix: Revised Deadline Extraction

- [x] **[DONE] Root-Cause Diagnosis**
  - Inspected real user notice (`Screenshot 2026-10-22 at 9.34.07 AM.png`).
  - Confirmed OCR text cleanly captured the extension clause: `"the last date for submitting the Complete/Proper documents... has been extended upto 15th February, 2021"`.
  - Identified failure points: extraction prompt lacked extension reasoning, and backend lacked deterministic extension resolution/validation.

- [x] **[DONE] Deadline Extension Resolution & Disambiguation**
  - Added `resolve_deadline_extensions()` deterministic analyzer in `backend/extraction_service.py`.
  - Supported extension patterns: `"extended to"`, `"extended upto"`, `"last date is extended till"`, `"revised deadline"`, `"applications will now be accepted until"`.
  - Accurately distinguished revised submission deadlines from publication dates (`"Dated: 08.02.2021"`), reference dates (`"Reference: Notice Dated 15.01.2021"`), and academic sessions (`"2020-21"`).
  - Maintained zero hallucination policy: dates lacking explicit years are flagged as ambiguous for review without inventing years.
  - Conflict detection: documents containing conflicting revised dates are flagged with `requires_review = True`.

- [x] **[DONE] Deterministic Validation & Fallback Layer**
  - Overwrites model errors when the model selects superseded original dates or publication dates.
  - Synthesizes actionable obligation task if model generates 0 tasks for an explicit extension notice.
  - Preserves original deadline in `t.original_deadline` and task description context (`"Extended from original deadline: ..."`).
  - Ensures evidence quote is verified verbatim from source text.

- [x] **[DONE] Regression Test Suite**
  - `backend/test_deadline_extension.py`: 8 tests covering original + extension, multiple notice dates, ambiguous year, conflicting extensions, notice without extension, OCR image notice, model error correction, and daily briefing display.
  - Total 51 backend tests passing (100% pass rate).

---

## Milestone 4.2: Time-Aware Tasks, HEIC Support & OCR Robustness

- [x] **[DONE] Authoritative Backend Clock & Timezone Architecture**
  - Implemented `backend/time_service.py` using Python timezone-aware `datetime` and `zoneinfo`.
  - Application timezone configurable via `SLOTHOS_TIMEZONE` with default dynamically derived from local machine timezone (e.g. `IST` UTC+05:30).
  - Clean API endpoint `GET /api/time` returning current ISO 8601 timestamp, configured timezone, and local calendar date without exposing document contents.
  - Header badge displaying active server clock and timezone on the frontend.

- [x] **[DONE] Deterministic Deadline Intelligence & Dynamic Evaluation**
  - Created `calculate_deadline_status()` service evaluating 6 deterministic states: `overdue`, `due_today`, `upcoming`, `completed`, `dismissed`, `needs_review`.
  - Date-only deadlines evaluated with calendar-day boundaries in local timezone (tasks remain `due_today` across the entire day until local midnight).
  - Timestamp deadlines evaluated with timezone-aware comparisons.
  - Completed and dismissed tasks cleanly decoupled from overdue counts.
  - Historical deadlines (e.g. 2021) preserved truthfully without fabricating modern years or rejecting past deadlines.
  - User-edited deadlines preserved without being silently overwritten.
  - Human-readable expired messages: e.g. "This deadline passed on 15 February 2021 (2075 days ago)."
  - Enriched Daily Briefing (`GET /api/briefing`) prioritizing overdue items first, with dedicated overdue and due-today count cards.
  - Filterable Tasks tab with dedicated "Overdue" and "Due Today" filter buttons and dynamic pill badges.

- [x] **[DONE] HEIC / HEIF Photo Support & Compatible Previews**
  - Added `.heic` and `.heif` support in `backend/document_service.py` with `pillow-heif` integration.
  - ISOBMFF brand and magic-byte signature validation (`ftypheic`, `ftypmif1`, `ftypheix`, etc.).
  - Preserved original uploaded HEIC file completely intact on disk with SHA-256 deduplication and UUID naming.
  - Dynamic in-memory JPEG preview endpoint (`GET /api/documents/{id}/file?preview=true`) enabling standard browser rendering without modifying disk storage.
  - Updated frontend dropzone, file input, and previews to seamlessly accept and render HEIC photos.

- [x] **[DONE] Local OCR Robustness Enhancements**
  - Blank image fast-path detection (`extrema[0] == extrema[1]`) returning empty text safely without running OCR processes.
  - Gentle contrast enhancement (`ImageOps.autocontrast`) for faint scans while retaining original image fidelity.
  - Lossless PNG scratch processing for Apple Silicon Neural Engine Vision OCR (`VNRecognizeTextRequest`).
  - Transparent evidence labels in UI distinguishing OCR text quotes from direct document quotes.

- [x] **[DONE] Comprehensive Regression Test Suites**
  - `backend/test_time_intelligence.py`: 12 automated unit tests with injectable mock clocks covering overdue, due_today, upcoming, completed/dismissed, ambiguous year, 2021 historical deadline, explicit timezone comparison, briefing counts, midnight rollover, user-edited preservation, and time API.
  - `backend/test_heic_ocr.py`: 7 automated unit tests covering valid HEIC upload and OCR extraction, in-memory preview, missing decoder handling, corrupt/disguised file rejection, dimension limits (>10k px), blank image handling, and end-to-end task extraction & deletion.
  - All 70 backend tests passing across 7 test suites.
  - Verified production build (`tsc -b && vite build`).

---

## Milestone 5: Visible Live Clock & Cross-Document Intelligence

- [x] **[DONE] Visible Live Header Clock**
  - Updated `GET /api/time` to return `display_time` (e.g. `10:54 AM IST · 22 Oct 2026`), `time_str`, and `date_str`.
  - Frontend auto-refresh interval (every 30 seconds) synchronizing with backend-authoritative clock.
  - Timer cleanup on component unmount to prevent leaks.
  - Graceful offline error handling (`Clock: Offline` badge) without crashing or showing stale misleading timestamps.
  - Removed redundant clock emoji (`🕐`) for a crisp, responsive header.

- [x] **[DONE] Local Cross-Document Analysis Engine (`backend/cross_doc_service.py`)**
  - Privacy guarantee: Local Ollama + Gemma 2 only, zero cloud APIs or telemetry.
  - Untrusted document isolation: Text enclosed in `<document_content>` tags with strict injection defenses.
  - Resource protection: Bounded document count (2 to 8 documents) and total character limit (25,000 characters).
  - Empty or failed OCR handling without fabricating content.
  - Strict evidence attribution: Verbatim quotation verification strictly against the specific cited document ID.

- [x] **[DONE] Cross-Document Relationship Intelligence**
  - Related documents: Identifies invoice numbers, account IDs, organizations, amounts, and dates across bills, receipts, and reminders.
  - Payment & amount discrepancies: Honest reporting of unverified payments ("Payment evidence was not found in the selected documents") without unfounded assertions of fraud or nonpayment.
  - Deadline changes & conflicts: Reuses deterministic deadline-extension resolver to detect revisions vs original dates, flagging unresolvable conflicts for human review.
  - Consolidated action summary: Synthesizes collective implications, overdue/upcoming actions via real-time deadline status, and missing information.

- [x] **[DONE] Persistence & API Layer**
  - SQLite table `cross_document_analyses` with duplicate analysis caching (`find_recent_analysis_for_docs` bypassable via `force_refresh=True`).
  - Graceful document deletion handling: Marking historical analyses with `has_partial_data = 1` and user warnings when source documents are deleted.
  - Endpoints:
    - `POST /api/analyses/cross-document`: Perform or retrieve cached analysis.
    - `GET /api/analyses/cross-document`: List historical analyses.
    - `GET /api/analyses/cross-document/{id}`: Get detailed analysis with findings and active source documents.
    - `DELETE /api/analyses/cross-document/{id}`: Delete analysis record.

- [x] **[DONE] Frontend Cross-Doc Experience**
  - Added `Cross-Doc` tab with document multi-selection checkboxes and selected count badge.
  - Consolidated summary banner with missing information alerts.
  - Category filter pills (`All`, `Related`, `Discrepancies`, `Deadlines`, `Summary`).
  - Expandable finding cards with review badges, suggested actions, verified verbatim quotes, and "Open Source Document" inspector.
  - Past analyses history drawer for instant review without re-running inference.

- [x] **[DONE] Critical Bug Fix: Cross-Document Runtime Error ('str' object has no attribute 'get')**
  - Diagnosed exact root cause: in `backend/cross_doc_service.py` (`_apply_deterministic_checks`), a string deadline (`revised`) was passed directly to `calculate_deadline_status(revised)` which expected a task mapping and attempted `task.get("status")`.
  - Added defensive normalization in `backend/time_service.py` to accept string deadlines or task mappings gracefully without crashing.
  - Corrected `_apply_deterministic_checks` to construct task mappings and check `deadline_stat.get("deadline_status") == "overdue"`.
  - Added schema validation guards in `_process_findings` to handle findings and evidence formatted as strings or non-dict structures.
  - Guaranteed `_parse_json_safely` always returns a dictionary, safely wrapping list returns and malformed outputs.
  - Enhanced cache retrieval to defensively validate finding entries without crashing.
  - Added 6 new deterministic regression tests (tests 16–21 in `backend/test_cross_doc.py`) expanding backend test suite to 91 passing tests.
  - Verified live 3-document flow (2 related water utility docs + 1 unrelated college notice) with local Gemma 2.

- [x] **[DONE] Comprehensive Regression & Verification Suite**
  - `backend/test_cross_doc.py`: 21 automated unit tests covering all relationship types, evidence attribution, hallucinated quotes, malformed JSON, empty OCR, duplicate caching, document deletion impact, text limits, prompt isolation, 3-document related/unrelated mixtures, string finding normalization, unexpected evidence types, and corrupted cache handling.
  - Total 91 backend tests passing across 8 test suites (100% pass rate).
  - Verified live inference with real local Gemma 2 (`gemma2:2b`) on 3 ingested documents.
  - Verified frontend production build (`tsc -b && vite build`).

---

## Milestone 5.1: Fix False Cross-Document Relationships

- [x] **[DONE] Relationship Assessment Gate (`backend/cross_doc_service.py`)**
  - Introduced deterministic identifier and party extraction (`extract_identifiers`, `check_explicit_reference`, `check_shared_title_or_parties`).
  - Implemented graph clustering (`assess_document_relationships`) assessing document sets into: `related`, `partially_related`, `unrelated`, and `inconclusive`.
  - Disallowed establishing relationships solely on matching dates, generic org names, or shared deadline presence.
  - Flagged scans with insufficient alphanumeric characters as `inconclusive`.
  - Integrated relationship assessment output directly into prompt context and Pydantic schemas (`CrossDocAnalysisResult`).

- [x] **[DONE] Isolation of Standalone Facts vs Cross-Document Findings**
  - Isolated single-document deadline extensions into `individual_observations` with `standalone_observation` category.
  - Filtered cross-document discrepancies and deadline conflicts so they only apply to meaningfully related subsets.
  - Replaced cross-document findings for unrelated sets with a single truthful statement: "No meaningful relationship found", accompanied by the exact required explanation text.
  - Preserved water payment reconciliation: verified $45.50 invoice and $45.50 receipt as consistent payment confirmation without false nonpayment or deadline conflict claims.
  - Preserved review flagging for payment reminders with differing amounts without declaring fraud.

- [x] **[DONE] Schema & Database Compatibility (`backend/database.py`)**
  - Added auto-migration in `init_db()` for new columns: `relationship_status`, `relationship_explanation`, `related_document_ids`, `unrelated_document_ids`, `individual_observations_json`.
  - Updated CRUD operations: `insert_analysis`, `get_analysis`, `find_recent_analysis_for_docs`, and `list_analyses`.
  - Automatically invalidated/bypassed legacy cached records lacking a valid `relationship_status` so all queries trigger a clean evaluation.

- [x] **[DONE] Frontend Relationship Gate UI (`frontend/src/App.tsx`, `frontend/src/index.css`)**
  - Displayed prominent Relationship Gate Banner with color-coded badges:
    - `✓ Related documents` (emerald)
    - `⚡ Partially related` (amber)
    - `✕ No meaningful relationship found` (rose) with "Select Different Documents" button
    - `? Relationship inconclusive` (slate)
  - Suppressed misleading filter pill counts (`Discrepancies`, `Deadline Conflicts`) when documents are unrelated.
  - Implemented dedicated "Individual Document Observations" section rendering standalone document facts with evidence modal inspection.
  - Verified production build (`npm --prefix frontend run build`).

- [x] **[DONE] 10 Deterministic Regression Tests (`backend/test_cross_doc.py`)**
  - Test 22: Water receipt + college notice → `unrelated`, 0 cross-doc conflicts or discrepancies.
  - Test 23: Water invoice + matching receipt → `related`, payment confirmed consistent.
  - Test 24: Water invoice + matching receipt + college notice → `partially_related`, college notice isolated.
  - Test 25: Invoice + receipt + differing reminder ($49.50) → review discrepancy without fraud accusation.
  - Test 26: Same generic date but unrelated subjects → `unrelated`.
  - Test 27: Matching invoice and account number → `related`.
  - Test 28: Verifiable explicit cross-document reference → `related`.
  - Test 29: Insufficient OCR text → `inconclusive`.
  - Test 30: Malformed model output & corrupted cached relationship data handled gracefully.
  - Test 31: Verbatim evidence attribution verified for all displayed cross-document findings.
  - 101 backend unit tests passing across 8 suites (100% pass rate).

- [x] **[DONE] Live Verification with Local Gemma 2 (`gemma2:2b`)**
  - Live Scenario 1 (Water Receipt + College Notice): returned `unrelated`, exact required explanation, 0 deadline conflicts, 0 payment discrepancies, 1 individual observation.
  - Live Scenario 2 (Water Invoice + Receipt + College Notice): returned `partially_related`, water docs confirmed consistent ($45.50), college notice isolated, 0 false conflicts.

---

## Milestone 6: Ask SlothOS, Evidence-Grounded Local Assistant

- [x] **[DONE] Dedicated Ask Service & Deterministic Context Retrieval (`backend/ask_service.py`)**
  - Lightweight identifier and keyword ranking (`_score_documents`) prioritizing exact matches on invoice numbers, account IDs, and filenames.
  - Context bounds: Max 25,000 characters total context, max 4 retrieved documents for full library scope, max 8 selected documents.
  - Active task context retrieval (`_filter_relevant_tasks`) with real-time dynamic deadline status.
  - Integration with cross-document relationship gate (`assess_document_relationships`) to avoid false cross-document connections.
  - Integration with authoritative backend time service (`get_current_time`) for grounded temporal reasoning.

- [x] **[DONE] Evidence-Grounded Answering & Verbatim Quote Verification**
  - Prompt injection defense: all user documents framed in `<document_content>` tags as passive untrusted data.
  - Structured output schema (`AskResponse`) with `answer`, `answer_status`, `sources`, `verified`, `uncertainties`, `suggested_actions`, and `proposed_task_changes`.
  - Verbatim quotation validation (`_verify_sources`): checks exact or whitespace-normalized substrings strictly against the cited document ID.
  - Unsupported or hallucinated quotes flagged with `verified=False`.
  - Honest missing information reporting: returns `answer_status="insufficient_evidence"` without fabricating answers.
  - Payment claim honesty: distinguishes between "no payment evidence found in documents" and "not paid".

- [x] **[DONE] Safe Proposed Actions Architecture**
  - Model returns typed task change proposals (`ProposedTaskChange`).
  - Zero automatic task mutations; frontend displays explicit confirmation cards.
  - Confirmation triggers validated calls to existing `/api/tasks` endpoints.

- [x] **[DONE] Local SQLite Conversation Persistence (`backend/database.py`)**
  - Created `conversations` and `messages` tables with indexes.
  - Implemented `ConversationRepository` with `create_conversation`, `get_conversation`, `list_conversations`, `update_conversation`, `delete_conversation`, `add_message`, `get_messages`.
  - Safe conversation deletion: cascade deletes messages while strictly preserving documents and tasks.

- [x] **[DONE] Dedicated API Endpoints (`backend/main.py`)**
  - `POST /api/ask`: Process evidence-grounded questions with conversation ID and scope controls.
  - `GET /api/conversations`: List past conversations with message counts and timestamps.
  - `GET /api/conversations/{id}`: Retrieve conversation and chronological messages.
  - `DELETE /api/conversations/{id}`: Delete conversation.

- [x] **[DONE] Frontend Ask SlothOS Tab Experience (`frontend/src/App.tsx`, `frontend/src/index.css`)**
  - Dedicated `Ask SlothOS` navigation tab with past conversation count badge.
  - Responsive layout with past conversations sidebar (new chat, switch conversation, delete with confirmation).
  - Scope selector: "Full Local Library" vs "Selected Documents" with document selection chips.
  - Welcome starter cards for instant exploration.
  - Chat bubbles with answer status badges (`✓ Answered`, `⚡ Partially Answered`, `✕ Insufficient Evidence`, `? Needs Clarification`).
  - Supporting evidence cards with verbatim quote badges (`✓ Verified quote` or `⚠ Unverified quote`) and "View Document" button opening the document modal.
  - Uncertainties alert box and suggested action pills.
  - Proposed Task Change cards with "Confirm & Apply Task" buttons and success feedback.
  - Privacy indicator: `🔒 100% Local Intelligence (gemma2:2b)`.

- [x] **[DONE] 16 Deterministic Regression Tests (`backend/test_ask.py`)**
  - Test 1: Question validation and oversized input rejection.
  - Test 2: Relevant document retrieval via keyword and identifier scoring.
  - Test 3: Task and deadline question answering with real-time status.
  - Test 4: Explicit document scoping (`scope="selected"`).
  - Test 5: Unrelated documents not being conflated.
  - Test 6: Verbatim source quotation verification.
  - Test 7: Unsupported quotations flagged (`verified=False`).
  - Test 8: Insufficient evidence handled honestly.
  - Test 9: Malformed JSON and unexpected output types handled gracefully.
  - Test 10: Ollama connection error (503) and timeout (504) handling.
  - Test 11: Prompt injection defense inside uploaded documents.
  - Test 12: Conversation persistence, retrieval, and deletion lifecycle.
  - Test 13: Conversation deletion preserving documents and tasks.
  - Test 14: Proposed task mutations not executed before confirmation.
  - Test 15: Confirmed task changes use existing validated task lifecycle.
  - Test 16: Conversation and context size bounds enforcement.
  - 117 total backend unit tests passing across 9 test suites (100% pass rate).

- [x] **[DONE] Live Verification with Local Gemma 2 (`gemma2:2b`)**
  - Water payment question ("Did I pay the Acme water bill?"): answered positively with verified quote citing `acme_water_receipt.txt` ($45.50 on Nov 2, 2026).
  - College deadline question ("What is the deadline for college admission?"): answered correctly with verified quote citing `Screenshot 2026-10-22 at 9.34.07 AM.png` (February 15, 2021).
  - Missing evidence question ("What is my car insurance policy number?"): handled honestly as `needs_clarification`/insufficient evidence with uncertainties flagged, zero hallucinated policy numbers.

---

## Milestone 6.1: Critical Ask SlothOS Relationship & Evidence Grounding Fix + Left Sidebar Navigation

- [x] **[DONE] Bug 1: Deterministic Relationship Assessment in Ask SlothOS**
  - Implemented `is_relationship_query(question)` detecting variations: "Are doc A and doc B related?", "Do these documents concern the same transaction?", "Is this receipt connected to this notice?", "Do these files refer to the same account or obligation?".
  - Implemented `resolve_referenced_documents()` matching exact named documents, IDs, or distinct inferred subjects without silently pulling unrelated records.
  - When user names two documents (e.g. water receipt and college notice), evaluates the relationship between those exact documents using the deterministic Milestone 5.1 relationship gate (`assess_document_relationships`).
  - If `unrelated`: states clearly that no relationship was found, explains the subject distinction, cites only representative subject evidence from the two queried documents, and never attaches an unasked third document (such as the water invoice).
  - If `partially_related`: explains precisely which documents are connected (e.g. receipt + invoice via AC-44219/INV-8821) and cleanly isolates the unrelated document (college notice).
  - If `inconclusive`: reports insufficient evidence honestly with uncertainty notes.
  - If ambiguous (fewer than 2 documents resolved and none selected): returns `needs_clarification` prompting the user to name or select documents.
  - Blocks Gemma from overriding an `unrelated` result with an unsupported affirmative answer.

- [x] **[DONE] Bug 2: Quotation Authenticity & Claim-Relevance Validation Layer**
  - Implemented `check_quote_relevance()` distinguishing quotation authenticity (verbatim substring existence) from quotation relevance (substantive support for the claim).
  - Deadline claims: validates that quotation contains explicit dates or deadline/extension language. If the model provided an authentic but irrelevant sentence (e.g., candidate roll number instructions), automatically replaces it with the deterministic extension sentence from `resolve_deadline_extensions()`:
    `"the last date for submitting the Complete/Proper documents) via return mail has been extended upto 15th February, 2021, failing which their admission will stand cancelled automatically."`
  - If no relevant quotation exists in the document, flags `verified = False` and records an uncertainty note rather than falsely marking the answer as fully verified.
  - Payment claims: enforces that citations contain payment amounts or transaction/receipt keywords.

- [x] **[DONE] Phase 6.1 Navigation Layout: Dedicated Left Sidebar**
  - Top Horizontal Header: Clean, uncluttered layout keeping only brand icon, "SlothOS" wordmark, tagline "Drop it. Forget it. It's handled.", backend connectivity status, local Gemma 2 readiness badge, and authoritative live clock badge. All navigation tabs removed from top header.
  - Dedicated Left Sidebar: Houses all 6 primary navigation tabs (Overview, Inbox, Tasks, Cross-Doc, Ask SlothOS, Settings) with icons, dynamic badge counts, active violet-glow indicator, and keyboard focus states.
  - Responsive Behavior: Sticky sidebar on desktop/laptop expanding content width to 1400px; accessible slide-out mobile drawer with hamburger toggle button and backdrop overlay on tablets and mobile screens (<= 768px). Automatically closes drawer upon tab selection.

- [x] **[DONE] Regression Test Suite & Verification**
  - 7 new regression tests in `backend/test_ask.py` (Tests 17–23) verifying:
    - Water receipt + college notice returns negative result without citing invoice.
    - Water receipt + invoice correctly recognized as related via AC-44219 / INV-8821.
    - Partially related 3-doc set isolates college notice.
    - College deadline query cites Feb 15, 2021 extension sentence, not roll number.
    - Verbatim irrelevant quote rejected for deadline when no extension exists.
    - Correct answer with missing evidence marked `verified = False`.
    - Ambiguous relationship query prompts for clarification.
  - Full backend test suite passing: 124 tests across 9 test suites (100% pass rate).
  - Frontend production bundle built cleanly in 90ms with zero errors (`tsc -b && vite build`).
  - Live local Gemma 2 inference verified for all 3 key user queries.

---

## Milestone 6.2: Ask SlothOS Generalization & Anti-Hardcoding Audit

- [x] **[DONE] Audit for Production Hardcoding & Question-Specific Shortcuts**
  - Inspected `backend/ask_service.py`, `backend/cross_doc_service.py`, `backend/extraction_service.py`, retrieval scoring, prompts, and frontend Ask UI.
  - Removed domain shortcut lists (`["receipt", "notice", "invoice", "bill", "college", "admission", "water", "dental", "gym"]`) and compound branches (`"water receipt"`, `"water invoice"`, `"water bill"`, `"college notice"`, `"admission notice"`) in `resolve_referenced_documents()`.
  - Implemented dynamic tokenization, n-gram extraction, filename base matching, and inferred subject scoring in `_score_document_mention()`.
  - Distinguished and preserved legitimate deterministic safeguards:
    - Authoritative backend timezone and live clock calculations.
    - Verbatim substring citation checks and claim-type relevance gates (`check_quote_relevance`).
    - Deterministic relationship connected-component isolation and cross-document link detection (`assess_document_relationships`).
    - Regex-based revised deadline extension resolution (`resolve_deadline_extensions`).

- [x] **[DONE] Retrieval Boundaries & Small-Library Isolation**
  - Resolved defect in `retrieve_context()` where broad library retrieval previously included unrelated documents whenever `len(all_docs) <= MAX_RETRIEVED_DOCS`.
  - Bound full-library retrieval to positive keyword/subject matches (`score > 0`) or explicit overview questions ("what documents do I have", "summarize my documents").
  - Added token stemming (`get_stems` for plural/singular forms) for robust dynamic keyword matching.
  - Ensured strict exclusion of non-selected documents when `scope == "selected"`.

- [x] **[DONE] Dynamic Question Test Matrix (`backend/test_generalization_audit.py`)**
  - 11 comprehensive automated tests using randomized temporary documents and tasks in isolated temporary SQLite databases:
    - `test_scenario_a_direct_fact_retrieval`: Random reference codes and amounts.
    - `test_scenario_b_paraphrased_questions`: Synonyms and alternative phrasing.
    - `test_scenario_c_multi_document_reasoning`: Fictional matching invoice & receipt.
    - `test_scenario_d_unrelated_documents_no_manufactured_link`: Fictional distinct domains without manufactured links.
    - `test_scenario_e_missing_information_reports_insufficient_evidence`: Absent facts return `insufficient_evidence` without hallucination.
    - `test_scenario_f_contradictory_information_disclosed`: Conflicting values disclosed in uncertainties.
    - `test_scenario_g_deadline_reasoning`: Past, present, future, ambiguous-year, and explicit extensions.
    - `test_scenario_h_evidence_integrity`: Verbatim match, document ID match, and claim relevance.
    - `test_scenario_i_follow_up_questions_in_conversation`: Multi-turn conversational follow-up context.
    - `test_scenario_j_proposed_task_actions_not_applied_automatically`: Proposed tasks require explicit user confirmation.
    - `test_scenario_k_retrieval_boundaries_and_small_library_isolation`: Selected scope strictness and small-library isolation.

- [x] **[DONE] Live Integration Verification with Local Gemma 2 (`backend/test_live_generalization.py`)**
  - Executed live integration suite against local Ollama `gemma2:2b` using fresh randomized temporary fixtures (`Vanguard Orbitals`).
  - Verified exact fact retrieval, honest `insufficient_evidence` response for missing policy numbers, and safe unconfirmed task action proposals.
  - Verified automatic and safe cleanup of all temporary records.

- [x] **[DONE] Verification & Safety Guarantees**
  - 135 total backend tests passing across 10 test suites (100% pass rate).
  - Frontend production bundle built cleanly in 89ms with 0 errors (`tsc -b && vite build`).
  - Real user data in `backend/data/slothos.db` verified intact and untouched.

---

## Milestone 6.3: Robust Ask Retrieval, Deadline Reasoning & Latency Audit

- [x] **[DONE] Document Retrieval Root Cause Fix (`backend/database.py`)**
  - Fixed `DocumentRepository.list_documents()` which omitted `extracted_text`, causing ranking and keyword searches to receive `None` for document body text.
  - Added `include_text: bool = False` parameter with explicit opt-in for full-text retrieval pipelines.

- [x] **[DONE] Dynamic Multi-Signal Ranking Pipeline (`backend/ask_service.py`)**
  - Replaced naive keyword search with multi-signal ranker: token stemming (`get_token_stems`), phrase n-grams (`extract_query_phrases`), identifier extraction, header boost, subject matching, and multi-intent cohesion.
  - Implemented relative thresholding (`score >= max(8, int(top_score * 0.35))`) so relevant documents are retrieved while completely unrelated documents are excluded.
  - Handled deictic queries ("this document", "what does it say") and conversational greetings ("hello", "what can you do") gracefully.
  - Completely avoided hardcoded branches for "college", "admission", "deadline", or specific filenames.

- [x] **[DONE] Authoritative Temporal & Deadline Status Reasoning (`backend/ask_service.py`)**
  - Source deadlines extracted from verified text and evaluated against authoritative local clock (`2026-10-22`).
  - Correctly evaluates 15 February 2021 as overdue by >2000 days without assuming past deadlines are still actionable.
  - Extracted date and temporal status reported separately.

- [x] **[DONE] Quotation Authenticity, Claim Relevance & Evidence Rescue (`backend/ask_service.py`)**
  - Separated quotation authenticity (`is_authentic: bool`) from claim relevance (`is_relevant: bool`) and overall verification (`verified: bool`).
  - Added automatic rescue mechanisms (`find_deadline_evidence_quote`, `find_payment_evidence_quote`) when models provide unverified, paraphrased, or irrelevant quotes.

- [x] **[DONE] Latency Instrumentation, Rate-Limit Audit & UI Badging**
  - Instrumented `/api/ask` and database `messages` schema to report and persist `total_duration_ms`, `retrieval_duration_ms`, `early_return`, `model_invoked`, and `model_duration_ms`.
  - Added non-intrusive latency breakdown and local Gemma vs deterministic badges to the Ask SlothOS UI message footer.
  - Updated quote badges to distinguish verified quotes from authentic quotes with unverified claims.

- [x] **[DONE] Automated Regression Suites & Verification**
  - Created 10 targeted regression tests in `backend/test_ask_audit_6_3.py` (10/10 pass).
  - All 145 backend tests pass cleanly across the entire repository.
  - Live local Gemma 2 verified: correctly answers `"What was the revised college admission deadline, and is it already in the past?"` in ~8.6s (retrieval: 1.12ms), cites authentic extension clause, and reports overdue status.
  - Frontend production build (`npm run build`) compiles cleanly in 90ms with 0 errors.

---

## Milestone 7.3: Signature Particle Sloth Animation

- [x] **[DONE] Reference Assets & Coordinate Extraction**
  - Verified and preserved reference assets `frontend/public/sloth_particles.png` (Image A) and `frontend/public/particles_background.png` (Image B).
  - Derived high-fidelity normalized particle target coordinates (`frontend/src/slothParticleData.ts`) capturing the friendly sloth silhouette with visible ears, distinct dark eye patches, central nose/muzzle, and broad outer head contour.
  - Extracted authentic color palette (vibrant purples, magentas, violets, cyans, teals, electric blues, warm ambers, golds, and sparkling whites) and geometric multi-shapes (circles, diamonds, triangles, squares, and hexagons with occasional hollow outlines).

- [x] **[DONE] Procedural Canvas 2D Engine & 4-State Animation Cycle**
  - Fully implemented in `frontend/src/ParticleCanvas.tsx` using native HTML5 Canvas 2D API (no external animation libraries).
  - Implemented 4 visual states with smooth easing and staggered arrival:
    - **State A (Ambient Field)**: Particles drift across the dark `#030308` space.
    - **State B (Assembly)**: Particles travel from surrounding space toward target positions with cubic easing and staggered delays.
    - **State C (Living Constellation)**: Sloth face shimmers and breathes with organic micro-orbital motion and glowing radial gradients.
    - **State D (Partial Dispersion & Reformation)**: Peripheral particles drift outward into the ambient field while core facial features stay anchored, then smoothly reform.
  - Implemented ambient field particles with proximity lines across the entire viewport.

- [x] **[DONE] Landing Page Integration, Responsiveness & Accessibility**
  - Updated `frontend/src/index.css` with responsive layout showcasing the sloth on desktop beside high-contrast marketing copy, and gracefully stacked on mobile/tablet.
  - Handled resize, DPR scaling, and tab visibility (`document.hidden` pauses rAF).
  - Full `prefers-reduced-motion` support with high-fidelity static constellation fallback.
  - Verified end-to-end CTA navigation: clicking "Enter SlothOS" enters the workspace; clicking "← Home" returns to the landing page. All 6 workspace tabs and 145 backend tests remain fully intact.

---

## Milestone 7.4 + 7.5: Complete UI Recovery, Premium Landing Page & Signature Particle Sloth

- [x] **[DONE] Anatomically Coherent, Feature-Aware Target Map (`frontend/src/slothParticleData.ts`)**
  - Generated deterministic 1,897-particle target map with strict anatomical feature segmentation:
    - Visible rounded ears at upper left and right `(±0.36, -0.22)`.
    - Two symmetrical, curved dark eye patches at `(±0.18, -0.02)` with dark core particles, pupil highlights, and luminous outer boundary contours.
    - Central inverted-triangle nose at `(0.0, 0.085)` with distinct nostrils.
    - Gentle smiling mouth curve `(nx: -0.11..0.11, ny: 0.180..0.158)` giving the sloth its signature serene expression.
    - Soft cream/gold muzzle framing the nose and tapering cheek contours.
  - 11-tuple particle schema `[nx, ny, hue, sat, lit, radius, shape, hollow, delay, isPeripheral, isCore]`.
  - Core feature anchoring (`isCore = 1`): facial landmarks remain recognizable even with bloom/connecting lines disabled and stay anchored during State D dispersion.

- [x] **[DONE] Procedural Canvas 2D Engine with Restrained Bloom (`frontend/src/ParticleCanvas.tsx`)**
  - Crisp geometric particles drawn first (circles, diamonds, triangles, squares, hexagons), followed by restrained bloom layer applied selectively to outer fur accent particles to prevent blurring eyes or nose.
  - Multi-state lifecycle: State A (Ambient Drift), State B (Staggered Cubic-Ease Assembly), State C (Living Constellation with organic breathing), State D (Peripheral Fur Dispersion while core features remain anchored).
  - Responsive layout engine: Desktop hero places sloth on right (`cx: 0.68, cy: 0.50`, scale up to 680px) alongside high-contrast copy; mobile screens (<992px) place sloth cleanly above hero content (`cy: 185px`, scale 210px) with dedicated top space.
  - Full lifecycle safeguards: `ResizeObserver` scaling, DPR clamping (max 2), `visibilitychange` background pause, pointer-events pass-through (`pointer-events: none`), and `prefers-reduced-motion` static fallback.

- [x] **[DONE] Complete Workspace UI Recovery & Styling Integration (`frontend/src/index.css`)**
  - Resolved 100 missing workspace CSS classes identified from DOM audit between `App.tsx` and `index.css`:
    - **Tasks**: `.tasks-toolbar`, `.filter-group`, `.filter-btn` with active glow pills, `.tasks-grid`, `.task-card` (with `.review-needed` and `.completed` borders), `.task-meta-bar`, `.deadline-message`, `.task-evidence`, `.pill-badge` priority and status chips.
    - **Cross-Doc**: `.doc-selection-grid`, `.doc-selection-item` cards with custom checkboxes, `.relationship-gate-banner` (related, partially related, unrelated, inconclusive), `.finding-card`, `.finding-category-badge` chips, `.finding-evidence-list`.
    - **Ask SlothOS**: `.ask-view-layout` two-column layout, `.ask-sidebar` past conversation cards, `.ask-main-chat` glass container, `.ask-scope-controls`, `.ask-starters-grid` prompt buttons, `.ask-msg-bubble` user/assistant bubbles, verified quote badges, proposed task cards with explicit confirmation, and `.ask-textarea` input box.
    - **Settings & Brand**: `.brand-about-card` with glowing logo and tagline, `.brand-pill` feature badges, `.audit-grid` 4-column model diagnostics, and modal preview details.
    - **Inbox**: `.doc-main-info`, `.doc-thumb-wrapper`, `.doc-thumbnail`, `.doc-type-icon` (PDF/TXT/IMG), `.doc-filename`, and `.doc-actions`.
  - Zero browser default buttons (`buttonface`), zero cramped filter controls, zero unexpected text selection backgrounds.

- [x] **[DONE] Automated Browser Verification & Test Suite Integrity**
  - Verified actual running application via automated Chrome DevTools Protocol (CDP) headless browser script (`verify_milestone_7_4_5.py`):
    - Desktop hero (`landing_desktop.png`): Assembled smiling sloth on right, ambient field across full hero, high-contrast headline on left.
    - Mobile hero (`landing_mobile.png`): Sloth mascot positioned in dedicated top space above clear headline and CTAs.
    - All 6 workspace tabs captured and verified: `tab_overview.png`, `tab_inbox.png`, `tab_tasks.png`, `tab_cross-doc.png`, `tab_ask.png`, `tab_settings.png`.
  - Frontend production build (`tsc -b && vite build`) compiles with 0 errors in 104ms.
  - Backend test suites pass 100% across all 88 unit & integration tests (`test_health.py`, `test_documents.py`, `test_tasks.py`, `test_images.py`, `test_cross_doc.py`, `test_ask.py`, `test_real_gemma.py`).
  - Genuine local Gemma 2 inference verified in 2.52s.

---

## Milestone 7.6 — Final Polish Milestone: Cinematic Particles, Perfect Mascot & Workspace Refinement

- [x] **[DONE] Dense, Anatomically Perfect Sloth Mascot & Controlled Dispersion (`slothParticleData.ts`, `ParticleCanvas.tsx`)**
  - Enriched target map to 2,406 deterministic particles with dense coverage across crown, forehead, temples, cheeks, and ears.
  - Zero "baldness" or hollow regions; dense fur silhouette maintains sharp anatomical definition at all times.
  - Reduced dispersion to ~6–8% of peripheral particles (`(p.disperseIndex % 14 === 0)`) with short drift (`0.08..0.16 * scale`).
  - Structural fur, ears, eyes with pupil highlights, central nose, muzzle, and smiling mouth permanently anchored.
  - Verified via `final_landing_desktop.png` and `final_landing_dispersing.png`.

- [x] **[DONE] Rebalanced Hero Composition & Mobile Responsiveness (`LandingPage.tsx`, `index.css`)**
  - Centered sloth mascot at `cx = 0.70`, `scale = min(w * 0.52, h * 0.82, 720)` on desktop.
  - Reduced dead space between headline, description, actions, and badges (`gap: 1.35rem;`).
  - Dedicated top space on mobile (`padding: 270px 1.5rem 4rem;`) preventing overlap.
  - Verified via `final_landing_desktop.png` and `final_landing_mobile.png`.

- [x] **[DONE] Continuous Particle Atmosphere Across Full Landing Page (`LandingPage.tsx`, `index.css`)**
  - Added dedicated fixed ambient canvas `<ParticleCanvas mode="ambient-only" particleCount={75} className="landing-ambient-canvas" />`.
  - Added subtle translucency to section backgrounds (`.landing-problem`, `.landing-how`, `.landing-caps`, `.landing-privacy`, `.landing-cta`).
  - Verified via `final_landing_scrolled.png`.

- [x] **[DONE] Subtle Ambient Atmosphere Across All 6 Workspace Tabs (`App.tsx`, `index.css`)**
  - Added shared ambient canvas `<ParticleCanvas mode="ambient-only" particleCount={55} className="workspace-ambient-canvas" />`.
  - Layered behind all cards with `position: fixed; inset: 0; pointer-events: none; z-index: 0; opacity: 0.55;`.
  - Never intercepts clicks, scrolling, or selection; respects `prefers-reduced-motion` and pauses on `visibilitychange`.

- [x] **[DONE] Overview Tab: Redesigned "Local Workspace Status" (`App.tsx`, `index.css`)**
  - Replaced implementation-centric "System Status & Environment Audit" with user-centric "Local Workspace Status".
  - Uses real backend data: Local AI Engine (`modelStatus`), Document Library (`documents.length`), Active Tasks (`tasks`), On-Device Processing (`health.ocr`).
  - Prominent Daily Life-Admin Briefing with live overdue, due today, and pending amount stats.
  - Verified via `final_tab_overview.png` and `final_tab_overview_populated.png`.

- [x] **[DONE] Inbox & Cross-Doc Tab: Upgraded Small Text Contrast (`index.css`)**
  - Replaced dim `#556080` text with readable `#cbd5e1` soft white across `.doc-meta`, `.doc-select-meta`, `.task-meta-bar`.
  - Maintained clear visual hierarchy without altering font sizes.
  - Verified via `final_tab_inbox.png` and `final_tab_cross-doc.png`.

- [x] **[DONE] Tasks Tab: Semantic Status Colors & Scan Indicators (`App.tsx`, `index.css`)**
  - Overdue: rose (`#fb7185`) badge and left border.
  - Due Today: warm orange (`#fb923c`) badge and left border.
  - Upcoming: cyan (`#38bdf8`) badge.
  - Needs Review / Pending: amber (`#fbbf24`) badge and left border.
  - Completed: teal (`#2dd4bf`) badge and left border.
  - Dismissed: neutral (`#94a3b8`) badge.
  - Priorities: High (`#fb7185`), Medium (`#fbbf24`), Low (`#60a5fa`).
  - Verified via `final_tab_tasks_populated.png`.

- [x] **[DONE] Ask SlothOS: Removed Hardcoded Starters & Refined Chat Edge (`App.tsx`, `index.css`)**
  - Removed 4 hardcoded question starter buttons ("Upcoming Deadlines", "Water Payment Status", etc.).
  - Added polished empty state with mascot avatar, feature pills (Evidence Grounded, Verbatim Quotes, 100% Private), and document selection guidance.
  - Added refined border on `.ask-main-chat` with gradient edge highlight and soft shadow.
  - Verified via `final_tab_ask.png`.

- [x] **[DONE] Full System Verification & Robustness**
  - Bidirectional upload order handling: matches bills and receipts regardless of whether bill or receipt is ingested first (`test_task_upload_orders.py`).
  - Startup reconciliation: automatically repairs corrupted/legacy receipt-derived tasks upon backend startup.
  - Ask SlothOS date/contradiction reconciliation & currency fidelity: prevents unsupported `update_deadline` proposals and preserves native currency (`₹850`).
  - Frontend production build (`npm run build`): compiles cleanly with zero TypeScript or Vite errors.
  - Backend test suite: 181/181 tests pass in ~3.0s.

---

## Milestone 8: Final Submission & Packaging

- [x] **[DONE] Clean DEV Challenge Documentation**
  - Updated [README.md](file:///Users/shreyansh/Desktop/PROJECTS/SlothOS/README.md) with concise DEV Challenge overview, feature breakdown, tech stack, and step-by-step setup guide.

- [ ] **[TODO] End-to-End Testing on Apple Silicon M4**
  - Validate memory footprint stays under 6 GB unified RAM during inference.
  - Validate zero external HTTP requests to remote AI hosts.

- [ ] **[TODO] Hacktoberfest Video & Demonstration**
  - Record workflow demonstration.
  - Finalize submission checklist.


