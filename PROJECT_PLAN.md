# SlothOS — Project Plan

> **Tagline:** *"Drop it. Forget it. It's handled."*  
> **Challenge:** Hacktoberfest Week 3 — *"Slow and Steady"*

---

## 1. Product Vision

Modern life demands constant administrative overhead: medical bills, renewal notices, lease contracts, warranty slips, and tax forms scattered across downloads and physical desks.

**SlothOS** is a cinematic, privacy-first, local-AI life-admin assistant. It eliminates manual document filing and deadline tracking:
1. **Drop:** Users upload documents (PDFs, images, receipts, contracts).
2. **Forget:** Local AI extracts structured entities, actionable tasks, and critical deadlines.
3. **Handled:** SlothOS synthesizes an evidence-backed daily briefing, citing specific source documents with zero remote data leakage.

---

## 2. Core Workflow

```
[User Document Drop]
        │
        ▼
[Local Extraction Pipeline]
  ├── PyPDF / Tesseract / OCR (Local Text Ingestion)
  └── Local SQLite + Embeddings (Local Metadata & Search)
        │
        ▼
[Local Gemma Reasoning Engine]
  ├── Ollama / llama.cpp (Open-Weight Gemma 2B / 9B)
  ├── Structured Task & Deadline Extraction (JSON Schema)
  └── Source-Linked Fact Synthesis
        │
        ▼
[SlothOS Dashboard & Daily Briefing]
  ├── Overview (System Health & Evidence-Backed Briefing)
  ├── Inbox (Document Repository & Extraction Status)
  ├── Tasks (Action Items, Deadlines & Reminders)
  └── Settings (Privacy Controls & Model Management)
```

---

## 3. Visual Identity & Creative Direction

SlothOS embraces a **cinematic, premium, dark, and immersive** aesthetic inspired by generative particle-art installations:

- **Color Palette:**
  - Background: Near-black (`#07080B`, `#0E1118`) with glassmorphism overlays.
  - Borders: Ultra-subtle luminance borders (`rgba(255, 255, 255, 0.08)`).
  - Typography: Pure white headers (`#F8FAFC`) with silver/slate body text (`#94A3B8`).
  - Accent Accents:
    - Restrained Electric Violet (`#8B5CF6`) — core intelligence & interactive highlights.
    - Warm Amber/Gold (`#F59E0B`) — deadlines & attention markers.
    - Bioluminescent Teal (`#14B8A6`) — verified source citations & health status.

- **Generative Particle Formations (Planned for Milestone 4):**
  - **Landing / Hero:** A responsive 3D particle-brain formation reacting gently to mouse movement.
  - **Process / Story Sections:** Flowing geometric particle streams visualizing document digestion.
  - **Insight & Daily Briefing:** A shimmering particle lightbulb coalescing when insights are generated.
  - **Document Processing Ring:** An orbiting particle sphere/ring active during local inference.

*(Note: Per milestone requirements, particle animations are deferred to subsequent milestones to prioritize verified architecture and zero-mock foundation).*

---

## 4. Architecture Proposal

| Layer | Technology | Rationale |
|---|---|---|
| **Frontend** | React 19 + TypeScript + Vite | Ultra-fast local development, strictly typed component model, lightweight bundle. |
| **Backend API** | Python 3.13 + FastAPI + Uvicorn | Async performance, automated OpenAPI docs, seamless Python ML/NLP library integration. |
| **Inference Engine** | Local Ollama Runtime (`http://localhost:11434`) | Open-source, Apple Silicon Metal acceleration, zero remote API dependencies. |
| **Foundation Model** | Google Gemma 2 (2B or 9B Q4_K_M) | Open weights, excellent reasoning-to-footprint ratio on consumer hardware (16GB RAM M4). |
| **Local Storage** | SQLite + Local File System | Zero cloud persistence, full user data sovereignty, instant backups. |

---

## 5. Main Milestones

```mermaid
graph TD
    M1[Milestone 1: Environment Audit & Foundation] --> M2[Milestone 2: Ingestion & Gemma Integration]
    M2 --> M3[Milestone 3: Task Extraction & Action Engine]
    M3 --> M4[Milestone 4: Daily Briefing & Particle UI]
    M4 --> M5[Milestone 5: Production Polish & Demo]
```

### Milestone 1: Foundation & Audit (Completed)
- [x] Environment and hardware capability audit.
- [x] Comprehensive documentation (`PROJECT_PLAN.md`, `TASKS.md`, `README.md`).
- [x] Minimal runnable FastAPI backend with verified `/api/health`.
- [x] Minimal runnable React + TypeScript + Vite frontend with 4-tab shell (`Overview`, `Inbox`, `Tasks`, `Settings`).
- [x] Zero mock or fabricated AI results.

### Milestone 2: Local Gemma AI Connection (Completed)
- [x] Verification of local Ollama runtime and downloaded `gemma2:2b` model.
- [x] Asynchronous local inference client (`backend/ollama_client.py`) targeting `http://localhost:11434`.
- [x] Live status endpoints (`/api/health`, `/api/model/status`).
- [x] Bounded AI test endpoint (`/api/model/test`) with input validation, error handling, and latency metrics.
- [x] Frontend interactive test UI for genuine local Gemma 2 inference.
- [x] Comprehensive automated test suites (mocked test suite + real model verification script).

### Milestone 3: Real Document Ingestion (Completed)
- [x] Upload endpoint (`POST /api/documents/upload`) supporting PDF and plain-text files.
- [x] Configurable size limits (default 10 MB) with streaming protection.
- [x] File type validation and safe handling of corrupt/empty documents.
- [x] Lightweight local text extraction using pure-Python `pypdf` and UTF-8 decoders (no cloud leakage).
- [x] Local SQLite persistence (`backend/database.py`) storing metadata, SHA-256 hash, and extracted text.
- [x] SHA-256 deduplication rejecting duplicate files with HTTP 409 Conflict.
- [x] Safe generated UUID filenames on disk (`documents/<uuid>.<ext>`), sanitizing user-supplied filenames.
- [x] Document listing, detail preview, and deletion endpoints (`GET /api/documents`, `GET /api/documents/{id}`, `DELETE /api/documents/{id}`).
- [x] Privacy protection ensuring health and status endpoints never expose document contents.
- [x] Connected Inbox tab with drag-and-drop upload zone, document listing, text viewer modal, and deletion.
- [x] 11 automated unit tests (`backend/test_documents.py`) using isolated temporary databases.

### Milestone 4: Evidence-Backed Task Extraction (Completed)
- [x] "Extract Actions with Gemma" action integrated into document viewer modal.
- [x] Prompt injection defense: document text framed as passive untrusted data within `<document_content>` tags.
- [x] Structured JSON schema enforcing tasks, explicit deadlines, financial amounts, and verbatim evidence quotes.
- [x] Verbatim evidence quote verification against original document text (flags unsupported claims for review).
- [x] Date ambiguity validation (flags dates lacking explicit 4-digit years, never invents deadlines).
- [x] Duplicate task prevention on repeated extraction runs.
- [x] Task management endpoints: create manual tasks, list, get, patch, confirm, complete, dismiss, and delete.
- [x] Functional Tasks tab: filtering by status, priority chips, evidence badges, review flags, and inline actions.
- [x] Daily briefing generator (`GET /api/briefing`) synthesizing honest high-signal summaries from real persisted tasks.
- [x] 9 automated unit tests (`backend/test_tasks.py`) covering extraction, malformed output, unsupported claims, ambiguous dates, duplicate prevention, and briefing synthesis.

### Milestone 4.1: Image Uploads & Local OCR (Completed)
- [x] Supported image formats: JPEG / JPG, PNG, and WebP, retaining full PDF and TXT support.
- [x] Dual extension & magic-byte validation (rejecting disguised executables or text files with image extensions).
- [x] Resource protection: Pillow decompression-bomb defense (`MAX_IMAGE_PIXELS = 25M`, `MAX_DIMENSION = 10,000`).
- [x] EXIF orientation auto-transposition for rotated smartphone photos.
- [x] On-device local OCR: Apple Silicon native Vision OCR (`VNRecognizeTextRequest` on Apple Neural Engine) with Tesseract (`pytesseract`) cross-platform support. Zero cloud APIs.
- [x] Raw document file serving (`GET /api/documents/{id}/file`) for secure local browser previewing.
- [x] Frontend updates: multi-file selection & drag-and-drop, image document badges (`doc-type-img`), list thumbnails, full-resolution image modal viewer, and distinct OCR status banner.
- [x] Evidence attribution transparency: tasks extracted from photos clearly indicate quote verification against OCR text.
- [x] 11 automated unit tests (`backend/test_images.py`) covering image formats, PDF/TXT regressions, misleading headers, size limits, corrupt files, blank images, duplicates, file previews, and local task extraction.

### Critical Bug Fix: Revised Deadline Extraction (Completed)
- [x] Diagnosed failure: Gemma prompt lacked extension instructions, and extraction pipeline lacked deterministic deadline resolution layer.
- [x] Deterministic extension analysis: `resolve_deadline_extensions()` identifies explicit extension triggers ("extended to", "extended upto", "revised deadline", "last date extended till"), parses revised dates, and identifies original dates.
- [x] Date disambiguation: Distinguishes revised submission deadlines from publication dates, reference dates, and academic sessions.
- [x] Ambiguous date defense: Missing years flagged as ambiguous requiring human review without inventing or guessing dates.
- [x] Deterministic correction layer: Automatically corrects superseded dates or missing model dates to actionable revised dates and records original deadline context.
- [x] Verbatim evidence: Quotes supporting the extension statement are verified verbatim from source text.
- [x] 8 automated regression tests (`backend/test_deadline_extension.py`) covering all 8 specified scenarios.

### Milestone 4.2: Time-Aware Tasks, HEIC Support & OCR Robustness (Completed)
- [x] Authoritative Backend Clock (`backend/time_service.py`):
  - Authoritative clock using Python's timezone-aware `datetime` and `zoneinfo`.
  - Configurable application timezone via `SLOTHOS_TIMEZONE` (defaults to local machine timezone e.g. `IST` UTC+05:30).
  - Isolated clock endpoint (`GET /api/time`) exposing ISO timestamp, configured timezone, and local calendar date without leaking document contents.
- [x] Deterministic Deadline Intelligence:
  - Reusable deadline status evaluator (`calculate_deadline_status`) supporting 6 deterministic states: `overdue`, `due_today`, `upcoming`, `completed`, `dismissed`, `needs_review`.
  - Calendar-day boundaries for date-only deadlines in configured timezone (task due today remains `due_today` across the full day until local midnight).
  - Timezone-aware timestamp comparisons for deadlines with explicit times.
  - Completed and dismissed tasks dynamically decoupled from overdue counts.
  - Human-readable expired deadline messaging: e.g. "This deadline passed on 15 February 2021 (2075 days ago)."
  - Historical deadlines (e.g. 2021) preserved accurately and marked overdue without corrupting dates or shifting years.
  - Enriched Daily Briefing with priority sorting (overdue tasks first) and distinct overdue/due-today counts.
- [x] HEIC / HEIF Photo Support:
  - Integrated `pillow-heif` decoder with ISOBMFF signature & magic-byte validation (`ftypheic`, `ftypmif1`, etc.).
  - Original `.heic` files stored completely intact with UUID naming and SHA-256 deduplication.
  - In-memory JPEG preview endpoint (`GET /api/documents/{id}/file?preview=true`) enabling universal browser rendering without altering disk originals.
  - Frontend drag-and-drop and file input acceptance for `.heic` and `.heif` images.
- [x] Local OCR Robustness:
  - Blank image fast-path detection (`extrema[0] == extrema[1]`) returning empty text safely without spawning OCR binaries.
  - Gentle image contrast enhancement (`ImageOps.autocontrast`) for faint scans while preserving original document integrity.
  - Lossless PNG scratch files for Apple Silicon Vision OCR (`VNRecognizeTextRequest`).
  - Clear OCR evidence badge distinguishing text recognized from photos (`✓ Quoted claim verified in OCR text (review original photo)`).
- [x] 19 automated tests added:
  - 12 time-intelligence unit tests (`backend/test_time_intelligence.py`) covering past deadlines, today's deadlines, upcoming deadlines, completed/dismissed states, midnight rollover, and time API.
  - 7 HEIC & OCR unit tests (`backend/test_heic_ocr.py`) covering valid HEIC uploads, in-memory previews, missing decoder fallbacks, disguised files, oversized dimensions, blank images, and end-to-end lifecycle.
  - Total test suite: 70 passing tests across 7 test files.

### Milestone 5: Visible Live Clock & Cross-Document Intelligence (Completed)
- [x] Visible Live Clock:
  - Header clock display showing authoritative backend time (`10:54 AM IST · 22 Oct 2026`).
  - Periodic 30-second synchronization from `/api/time` with automatic timer cleanup on component unmount.
  - Graceful disconnection handling (`Clock: Offline` error state) preventing crashes or misleading timestamps.
  - Removed redundant clock emoji (`🕐`) for a sleek, compact, and responsive design.
- [x] Local Cross-Document Analysis Service (`backend/cross_doc_service.py`):
  - Local-only processing via Ollama & local Gemma 2 (zero cloud API leakage, untrusted `<document_content>` framing).
  - Bounded multi-document selection (minimum 2, maximum 8 documents; total text cap of 25,000 characters).
  - Empty or failed OCR handling without fabricating claims.
  - Strict evidence quotation verification against the specific cited source document (never verifying Doc A quotes against Doc B).
- [x] High-Value Cross-Document Relationship Detection:
  - Related documents: Identifies matching invoice numbers, account IDs, organizations, amounts, and dates.
  - Payment & amount discrepancies: Flags unconfirmed payments honestly ("Payment evidence was not found in the selected documents") without declaring fraud or nonpayment.
  - Deadline changes & conflicts: Reuses deterministic deadline-extension resolver to identify revised vs. superseded deadlines, flagging unresolved conflicts for review.
  - Consolidated action summary: Synthesizes collective implications, overdue/upcoming actions via real-time deadline status, and missing information.
- [x] Persistence & API Endpoints:
  - SQLite table `cross_document_analyses` with duplicate analysis caching (`force_refresh=True` bypass).
  - Graceful source document deletion handling (`has_partial_data = 1` and user warnings on historical records).
  - Endpoints: `POST /api/analyses/cross-document`, `GET /api/analyses/cross-document`, `GET /api/analyses/cross-document/{id}`, `DELETE /api/analyses/cross-document/{id}`.
- [x] Frontend Experience:
  - New `Cross-Doc` tab with document multi-selection checkboxes, count indicator, and `Analyze Together` trigger.
  - Consolidated summary banner, category filter pills (`All`, `Related`, `Discrepancies`, `Deadlines`, `Summary`).
  - Expandable finding cards with review badges, suggested actions, verbatim evidence quotes, and "Open Source Document" inspector.
  - Past analyses history drawer for instant review.
- [x] Automated Test Suite:
  - 15 unit tests in `backend/test_cross_doc.py` covering all relationship types, evidence attribution, hallucinated quotes, malformed JSON, empty OCR, duplicate caching, document deletion, text limits, and prompt isolation.
  - Total test suite: 85 tests passing across 8 suites.

### Milestone 5.1: Fix False Cross-Document Relationships
- [x] Pre-Analysis Relationship Gate:
  - Deterministic identifier extraction (`extract_identifiers`) matching invoice/bill numbers, account numbers, and explicit doc-to-doc references.
  - Connected-component clustering (`assess_document_relationships`) assessing documents into 4 explicit states: `related`, `partially_related`, `unrelated`, and `inconclusive` (e.g. insufficient OCR text).
  - Rejection of false relationships based solely on matching dates, generic org names, or shared deadline existence.
- [x] Strict Separation of Single-Document Observations:
  - Single-document deadline extensions or historical deadlines are isolated into `individual_observations` and never synthesized as cross-document "deadline conflicts".
  - For unrelated documents, all cross-document discrepancies and deadline conflicts are suppressed, returning "No meaningful relationship found".
- [x] Consistent Payment Reconciliation:
  - Matching invoice and receipt ($45.50 vs $45.50) recognized as consistent payment confirmation; Gemma's hallucinated "deadline conflict" (early payment before due date) and false nonpayment claims stripped.
  - Potential discrepancy (e.g. $49.50 reminder vs $45.50 invoice) flagged as requiring review without declaring fraud.
- [x] UI & Schema Integration:
  - Prominent Relationship Gate Banner with color-coded badges (`Related documents`, `Partially related`, `No meaningful relationship found`, `Relationship inconclusive`).
  - "Select Different Documents" quick action for unrelated sets.
  - Suppression of misleading discrepancy/conflict pill counts when documents are unrelated.
  - Dedicated "Individual Document Observations" section for isolated facts.
- [x] Regression & Verification Suite:
  - 10 new deterministic tests (tests 22–31 in `backend/test_cross_doc.py`) covering all Milestone 5.1 scenarios.
  - 101 backend unit tests passing with 0 errors across 8 suites.
  - Live local Gemma 2 validation for both 2-doc unrelated test and 3-doc partially-related water test.

### Milestone 6: Ask SlothOS, Evidence-Grounded Local Assistant
- [x] Dedicated Ask Service & Deterministic Retrieval:
  - Lightweight identifier and keyword ranking across ingested documents and active tasks.
  - Bounded prompt context (max 25,000 characters) and bounded conversation history (last 6 messages).
  - Explicit document scoping (`scope="selected"` vs `"all"`) with maximum 8 selected documents.
  - Integration with authoritative backend time service and dynamic deadline statuses.
  - Integration with cross-document relationship gate to prevent manufactured links.
- [x] Evidence-Grounded Local Gemma Answering:
  - Untrusted data isolation inside `<document_content>` tags with prompt injection defense.
  - Strict verbatim quote verification against specific cited document text; unverified or fabricated quotes marked `verified=False`.
  - Honest missing evidence reporting: `answer_status="insufficient_evidence"` and uncertainties list.
  - Safe proposed task changes: task mutations returned as typed proposals requiring explicit user confirmation before creation.
- [x] Conversation Persistence & Local SQLite Storage:
  - `conversations` and `messages` tables with cascade deletion.
  - Safe conversation deletion: removes messages while preserving all uploaded documents and saved tasks.
- [x] Frontend Ask SlothOS Experience:
  - Dedicated `Ask SlothOS` navigation tab with message count badge.
  - Interactive conversation sidebar (start new chat, switch conversations, delete with confirmation).
  - Scope selector with selectable document chips.
  - Welcome starter question cards for instant exploration.
  - Formatted assistant bubbles with status badges, quotation cards with "View Document" trigger, and proposed task confirmation cards.
- [x] Automated & Live Regression Suite:
  - 16 deterministic tests in `backend/test_ask.py` covering validation, retrieval, scoping, quotation verification, unverified flagging, injection defense, conversation lifecycle, and proposed actions.
  - Full backend test suite passing: 117 tests across 9 test suites.
  - Frontend production build verified (`npm --prefix frontend run build`).
  - Live local Gemma 2 validation for water payment confirmation, college admission deadline, and insufficient evidence scenarios.

### Milestone 6.1: Ask SlothOS Relationship & Evidence Grounding Fix + Left Sidebar
- [x] Bug 1: Deterministic Relationship Assessment:
  - Intent classification (`is_relationship_query`) and exact document resolution (`resolve_referenced_documents`).
  - Strict re-use of Milestone 5.1 relationship gate (`assess_document_relationships`) preventing Gemma hallucinations.
  - Unrelated queries return negative result with document subject distinctions; unasked documents (e.g. water invoice) are strictly excluded from context and citations.
  - Partially related sets identify connected components and isolate unrelated documents.
  - Ambiguous queries return `needs_clarification`.
- [x] Bug 2: Quotation Authenticity & Relevance Validation Layer:
  - `check_quote_relevance()` validates substantive claim support.
  - For deadline queries, irrelevant verbatim quotes (e.g. roll number instructions) are replaced by deterministic extension sentences from `resolve_deadline_extensions()`, citing Feb 15, 2021.
  - Irrelevant quotes without supporting extension are marked `verified=False` with explicit uncertainty notes.
- [x] Left Sidebar Navigation Layout:
  - Top Header: Uncluttered horizontal bar with sloth emblem, SlothOS wordmark, tagline "Drop it. Forget it. It's handled.", backend connectivity status, Gemma 2B model readiness, and live authoritative clock.
  - Dedicated Left Sidebar: Houses all 6 primary navigation tabs (Overview, Inbox, Tasks, Cross-Doc, Ask SlothOS, Settings) with icons, counts, and active violet-glow state.
  - Responsive Drawer: Fixed/sticky on desktop, sliding drawer with mobile hamburger toggle and backdrop on tablets and mobile screens.
- [x] Automated & Live Regression Verification:
  - 7 new regression tests in `backend/test_ask.py` (Tests 17–23).
  - 124 backend tests passing across 9 test suites (100% pass rate).
  - Frontend production bundle built cleanly in 90ms (`tsc -b && vite build`).
  - Live local Gemma 2 inference verified for all 3 key user queries.

### Milestone 6.2: Ask SlothOS Generalization & Anti-Hardcoding Audit
- [x] Comprehensive Production Audit for Hardcoding:
  - Inspected `backend/ask_service.py`, `cross_doc_service.py`, `extraction_service.py`, and frontend Ask UI.
  - Removed domain shortcut lists (`["receipt", "notice", "invoice", "bill", "college", "admission", "water", "dental", "gym"]`) and compound branches (`"water receipt"`, `"water invoice"`, `"college notice"`) in `resolve_referenced_documents()`.
  - Implemented dynamic tokenization, n-gram extraction, filename base matching, and inferred subject scoring in `_score_document_mention()`.
  - Preserved legitimate deterministic safeguards: verbatim quotation verification, date/amount relevance gates, and relationship connected-component isolation.
- [x] Retrieval Boundaries & Small-Library Isolation:
  - Corrected broad-library retrieval in `retrieve_context()` so unrelated documents with score 0 are not pulled in merely because `len(all_docs) <= MAX_RETRIEVED_DOCS`.
  - Added token stemming (`get_stems` for plural/singular forms) for robust dynamic keyword matching.
  - Maintained strict isolation for `scope == "selected"`.
- [x] Dynamic Question Test Matrix (`backend/test_generalization_audit.py`):
  - 11 comprehensive automated tests using randomized temporary documents and tasks in isolated temporary SQLite databases:
    - Scenario A: Direct fact retrieval (randomized identifiers, amounts, dates).
    - Scenario B: Paraphrased questions (synonyms and alternative phrasing).
    - Scenario C: Multi-document reasoning (matching random invoice and receipt).
    - Scenario D: Unrelated documents (fictional subjects, zero invented links).
    - Scenario E: Missing information (absent random facts -> `insufficient_evidence`).
    - Scenario F: Contradictory information (conflicting numbers disclosed in uncertainties).
    - Scenario G: Deadline reasoning (past, present, future, ambiguous-year, explicit extensions).
    - Scenario H: Evidence integrity (verbatim substring match, document ID match, claim relevance).
    - Scenario I: Follow-up questions (conversation context used appropriately across multi-turn).
    - Scenario J: Proposed task actions (no unconfirmed mutations, no fake placeholders).
    - Scenario K: Retrieval boundaries (selected scope strictness and small-library isolation).
- [x] Live Local Gemma 2 Verification (`backend/test_live_generalization.py`):
  - Executed live against local Ollama `gemma2:2b` using fresh randomized documents (`Vanguard Orbitals`).
  - Verified exact fact retrieval, honest `insufficient_evidence` response for missing policy number, and safe unconfirmed task action proposals.
- [x] Verification Suite:
  - 135 total backend tests passing (100% pass rate).
  - Frontend production build passing in 89ms (`tsc -b && vite build`).
  - Real user data preserved unchanged.

### Milestone 7: Daily Briefing Experience & Cinematic Particle Art
- [ ] Canvas/WebGL generative particle formations (responsive particle brain, lightbulb, sphere).
- [ ] Soundscapes / subtle audio feedback for "Slow and Steady" aesthetic.
- [ ] Complete end-to-end integration testing and final Hacktoberfest demo packaging.


---

## 6. Sponsor-Prize Strategy: "Slow and Steady" Challenge

The Hacktoberfest Week 3 "Slow and Steady" challenge rewards software that:
1. **Reduces cognitive burden:** Instead of frantic notification spam, SlothOS provides a single calm, high-signal briefing once a day.
2. **Prioritizes privacy over cloud convenience:** Real life-admin documents (medical records, financial bills, leases) should never touch third-party cloud servers. Local Gemma inference ensures total user autonomy.
3. **Transparent Sourcing:** AI models often hallucinate. SlothOS strictly enforces evidence-backed reasoning — every summary or task must cite the exact document and passage.

---

## 7. Explicit Acceptance Criteria

1. **Local-First Guarantee:** Zero network calls to remote AI APIs; all inference executes on `localhost`.
2. **Honest System Status:** The UI must never claim AI models are running if the local runtime is offline.
3. **Clean Code & Typings:** TypeScript compiles without errors (`tsc -b`), and Python code adheres to standard typing.
4. **Reproducible Setup:** Clear instructions enabling any user on macOS/Linux/Windows with standard Python and Node to run the system.
