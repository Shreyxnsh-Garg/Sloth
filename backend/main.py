from fastapi import FastAPI, HTTPException, UploadFile, File, status, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, HTMLResponse
from pydantic import BaseModel, Field, field_validator
from datetime import datetime, timezone
import platform
import shutil
import os
import uuid

from time_service import (
    get_configured_timezone,
    get_configured_timezone_name,
    get_current_time,
    calculate_deadline_status
)

from ollama_client import (
    OllamaClient,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    OllamaTimeoutError,
    OllamaError,
    DEFAULT_MODEL
)
from document_service import (
    DocumentService,
    InvalidFileTypeException,
    FileSizeLimitExceededException,
    EmptyFileException,
    CorruptDocumentException,
    DuplicateDocumentException,
    DocumentIngestionError,
    DEFAULT_MAX_UPLOAD_BYTES
)
from ocr_service import (
    OCRUnavailableError,
    get_ocr_engine_info
)
from extraction_service import (
    ExtractionService,
    TaskRepository,
    is_payment_receipt,
    PAYMENT_TASK_TITLE_PATTERNS
)

from database import AnalysisRepository, ConversationRepository
from cross_doc_service import (
    CrossDocAnalysisService,
    CrossDocAnalysisResult,
    MIN_DOCUMENTS,
    MAX_DOCUMENTS
)
from ask_service import (
    AskService,
    AskRequest,
    AskResponse
)
from graphify_service import GraphifyService

app = FastAPI(
    title="SlothOS API",
    description="Local-first AI life-admin assistant backend",
    version="0.5.0"
)

# Enable CORS for local Vite frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_reconciliation():
    """Safely repair corrupted persisted tasks from previous versions."""
    all_tasks = task_repo.list_tasks(status="pending")
    for t in all_tasks:
        doc_id = t.get("document_id")
        if not doc_id:
            continue
        doc = document_service.get_document(doc_id)
        if not doc:
            continue
        raw_text = doc.get("extracted_text", "")
        
        if is_payment_receipt(raw_text):
            title = t.get("title", "")
            if PAYMENT_TASK_TITLE_PATTERNS.search(title):
                task_repo.update_task(t["id"], {
                    "status": "dismissed",
                    "notes": f"{t.get('notes', '')} ℹ Automatically dismissed legacy task generated from a receipt.".strip()
                })
            elif t.get("deadline") is not None:
                task_repo.update_task(t["id"], {
                    "deadline": None,
                    "deadline_type": "none",
                    "notes": f"{t.get('notes', '')} ℹ Automatically cleared payment date acting as deadline.".strip()
                })

# Singletons for local inference, documents, and task extraction
ollama_client = OllamaClient()
document_service = DocumentService()
extraction_service = ExtractionService(ollama_client=ollama_client)
task_repo = TaskRepository()
analysis_repo = AnalysisRepository()
cross_doc_service = CrossDocAnalysisService(ollama=ollama_client)
conv_repo = ConversationRepository()
ask_service = AskService(ollama_client=ollama_client)
graphify_service = GraphifyService()


# --- Models for Model Testing ---
class ModelTestRequest(BaseModel):
    prompt: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Prompt text to test local Gemma inference. Bounded to 2000 characters."
    )
    system: str | None = Field(
        default=None,
        max_length=1000,
        description="Optional system prompt context."
    )
    model: str | None = Field(
        default=None,
        max_length=64,
        description=f"Model tag to query. Defaults to '{DEFAULT_MODEL}'."
    )

    @field_validator("prompt")
    @classmethod
    def validate_prompt_not_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Prompt cannot be empty or purely whitespace.")
        return cleaned


class ModelTestResponse(BaseModel):
    response: str
    model: str
    done: bool
    total_duration_ms: float
    prompt_eval_count: int
    eval_count: int
    eval_rate_tok_per_sec: float | None


# --- Models for Documents ---
class DocumentSummary(BaseModel):
    id: str
    original_filename: str
    file_type: str
    file_size: int
    sha256_hash: str
    page_count: int
    char_count: int
    processing_status: str
    error_message: str | None
    created_at: str
    updated_at: str


class DocumentDetail(DocumentSummary):
    extracted_text: str


# --- Models for Tasks ---
class TaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    deadline: str | None = Field(default=None, max_length=64)
    deadline_type: str = Field(default="explicit", max_length=32)
    amount: str | None = Field(default=None, max_length=64)
    priority: str = Field(default="medium", max_length=32)
    document_id: str | None = None
    notes: str | None = None

    @field_validator("title")
    @classmethod
    def validate_title_not_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Task title cannot be empty.")
        return cleaned


class TaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = None
    deadline: str | None = None
    deadline_type: str | None = None
    amount: str | None = None
    priority: str | None = None
    status: str | None = None
    notes: str | None = None


# --- Core System Endpoints ---
@app.get("/")
def read_root():
    return {
        "app": "SlothOS API",
        "tagline": "Drop it. Forget it. It's handled.",
        "status": "online",
        "version": app.version
    }


@app.get("/api/health")
async def health_check():
    ollama_path = shutil.which("ollama")
    status_info = await ollama_client.get_status(target_model=DEFAULT_MODEL)
    ocr_info = get_ocr_engine_info()

    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "runtime": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version()
        },
        "inference": {
            "engine": "ollama",
            "detected_cli": ollama_path is not None,
            "engine_path": ollama_path,
            "runtime_reachable": status_info["runtime_reachable"],
            "target_model": DEFAULT_MODEL,
            "model_available": status_info["model_available"],
            "status": "ready" if status_info["model_available"] else (
                "runtime_ready_model_missing" if status_info["runtime_reachable"] else "unreachable"
            ),
            "instructions": status_info.get("instructions")
        },
        "ocr": {
            "available": ocr_info["available"],
            "engine": ocr_info["engine"],
            "details": ocr_info["details"],
            "instructions": ocr_info.get("instructions")
        }
    }


@app.get("/api/time")
def get_system_time():
    """Authoritative system time endpoint exposing timezone-aware time and local date without private data."""
    tz = get_configured_timezone()
    now = get_current_time(tz)
    # Format readable display string e.g. "10:54 AM IST · 22 Oct 2026"
    raw_time = now.strftime("%I:%M %p")
    time_str = raw_time.lstrip("0") if raw_time.startswith("0") else raw_time
    tz_name = get_configured_timezone_name()
    date_str = now.strftime("%d %b %Y")
    display_time = f"{time_str} {tz_name} · {date_str}"

    return {
        "iso": now.isoformat(),
        "timezone": tz_name,
        "local_date": now.date().isoformat(),
        "formatted": now.strftime("%A, %B %d, %Y, %I:%M %p %Z"),
        "display_time": display_time,
        "time_str": time_str,
        "date_str": date_str
    }


# --- Model Status & Inference Endpoints ---
@app.get("/api/model/status")
async def get_model_status(model: str = DEFAULT_MODEL):
    """Report runtime reachability, requested model availability, and setup instructions."""
    status_info = await ollama_client.get_status(target_model=model)
    return status_info


@app.get("/api/ocr/status")
def get_ocr_status():
    """Report local OCR engine availability and setup instructions."""
    return get_ocr_engine_info()


@app.post("/api/model/test", response_model=ModelTestResponse)
async def test_model(req: ModelTestRequest):
    """Send prompt to local Gemma model and return genuine inference response."""
    target_model = req.model.strip() if req.model and req.model.strip() else DEFAULT_MODEL

    try:
        result = await ollama_client.generate(
            prompt=req.prompt,
            model=target_model,
            system=req.system
        )
        return ModelTestResponse(**result)
    except OllamaConnectionError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "Ollama Service Unavailable",
                "message": str(e),
                "resolution": "Start the Ollama daemon via the macOS app or `ollama serve` in a terminal."
            }
        )
    except OllamaModelNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "Model Not Found",
                "message": str(e),
                "resolution": f"Download the model using: ollama pull {target_model}"
            }
        )
    except OllamaTimeoutError as e:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={
                "error": "Inference Timeout",
                "message": str(e),
                "resolution": "The request took longer than 60s. Reduce prompt length or check system load."
            }
        )
    except OllamaError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "Inference Error",
                "message": str(e)
            }
        )


# --- Document Ingestion & Management Endpoints ---
@app.post("/api/documents/upload", status_code=status.HTTP_201_CREATED, response_model=DocumentSummary)
async def upload_document(file: UploadFile = File(...)):
    max_bytes = document_service.max_bytes
    chunk_size = 64 * 1024
    content = bytearray()

    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        content.extend(chunk)
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail={
                    "error": "File Too Large",
                    "message": f"File exceeds maximum allowed upload size of {max_bytes // (1024 * 1024)} MB."
                }
            )

    file_bytes = bytes(content)

    try:
        record = await document_service.ingest_file(
            file_bytes=file_bytes,
            original_filename=file.filename,
            content_type=file.content_type
        )
        return DocumentSummary(**record)
    except EmptyFileException as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Empty File", "message": str(e)}
        )
    except InvalidFileTypeException as e:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"error": "Unsupported Media Type", "message": str(e)}
        )
    except CorruptDocumentException as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Corrupt Document", "message": str(e)}
        )
    except OCRUnavailableError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "OCR Service Unavailable",
                "message": str(e),
                "resolution": "Install local OCR dependencies (e.g., Tesseract). Zero cloud fallback is permitted."
            }
        )
    except DuplicateDocumentException as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "Duplicate Document",
                "message": "A document with identical content has already been uploaded.",
                "existing_id": e.existing_document["id"],
                "original_filename": e.existing_document["original_filename"],
                "created_at": e.existing_document["created_at"]
            }
        )
    except FileSizeLimitExceededException as e:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail={"error": "File Too Large", "message": str(e)}
        )
    except DocumentIngestionError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Ingestion Failed", "message": str(e)}
        )


@app.get("/api/documents")
def list_documents():
    docs = document_service.list_documents()
    return {
        "documents": docs,
        "total": len(docs)
    }


@app.get("/api/documents/{document_id}", response_model=DocumentDetail)
def get_document_details(document_id: str):
    doc = document_service.get_document(document_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Document '{document_id}' not found."}
        )
    return DocumentDetail(**doc)


@app.get("/api/documents/{document_id}/file")
def get_document_file(document_id: str, preview: bool = False):
    """Serve the document file for previewing (e.g., in-browser image rendering)."""
    doc = document_service.get_document(document_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Document '{document_id}' not found."}
        )

    file_type = doc.get("file_type", "")
    if preview and file_type in ("heic", "heif"):
        preview_info = document_service.get_document_preview_bytes(document_id)
        if preview_info:
            img_bytes, media_type = preview_info
            return Response(content=img_bytes, media_type=media_type)

    file_info = document_service.get_document_file_info(document_id)
    if not file_info:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"File for document '{document_id}' not found."}
        )
    file_path, media_type = file_info
    filename = doc.get("original_filename", "document")
    return FileResponse(file_path, media_type=media_type, filename=filename)


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: str):
    success = document_service.delete_document(document_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Document '{document_id}' not found."}
        )
    return {
        "success": True,
        "deleted_id": document_id,
        "message": "Document deleted successfully."
    }


# --- Action Extraction Endpoints ---
@app.post("/api/documents/{document_id}/extract")
async def extract_actions_from_doc(
    document_id: str,
    model: str = Query(default=DEFAULT_MODEL)
):
    """Trigger local Gemma to extract actionable tasks and deadlines from a document."""
    doc = document_service.get_document(document_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Document '{document_id}' not found."}
        )

    try:
        extraction_result = await extraction_service.extract_actions_from_document(
            document_id=document_id,
            model=model
        )
        return extraction_result
    except OllamaConnectionError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "Ollama Service Unavailable",
                "message": str(e),
                "resolution": "Start the Ollama daemon via the macOS app or `ollama serve` in a terminal."
            }
        )
    except OllamaModelNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "Model Not Found",
                "message": str(e),
                "resolution": f"Download the model using: ollama pull {model}"
            }
        )
    except OllamaTimeoutError as e:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={
                "error": "Inference Timeout",
                "message": str(e),
                "resolution": "Gemma took too long to analyze this document. Try a smaller document or check system load."
            }
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": "Extraction Validation Error", "message": str(e)}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Extraction Failed", "message": str(e)}
        )


@app.get("/api/documents/{document_id}/extractions/latest")
def get_latest_doc_extraction(document_id: str):
    """Retrieve the most recent extraction summary for a document."""
    ext = task_repo.get_latest_extraction(document_id)
    if not ext:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": "No extraction found for this document."}
        )
    return ext


# --- Task Management Endpoints ---
@app.get("/api/tasks")
def list_tasks(
    status: str | None = Query(default=None),
    document_id: str | None = Query(default=None)
):
    """List actionable tasks, optionally filtered by status or document, enriched with dynamic deadline status."""
    tasks = task_repo.list_tasks(status=status, document_id=document_id)
    enriched = [{**t, **calculate_deadline_status(t)} for t in tasks]
    return {
        "tasks": enriched,
        "total": len(enriched)
    }


@app.post("/api/tasks", status_code=status.HTTP_201_CREATED)
def create_manual_task(req: TaskCreateRequest):
    """Create a manual task directly."""
    now_iso = datetime.now(timezone.utc).isoformat()
    task_id = str(uuid.uuid4())
    task_data = {
        "id": task_id,
        "document_id": req.document_id,
        "extraction_id": None,
        "title": req.title.strip(),
        "description": req.description.strip() if req.description else None,
        "deadline": req.deadline.strip() if req.deadline else None,
        "deadline_type": req.deadline_type,
        "amount": req.amount.strip() if req.amount else None,
        "priority": req.priority,
        "status": "confirmed",  # User-created tasks are confirmed by default
        "evidence_quote": None,
        "evidence_verified": 1,
        "requires_review": 0,
        "notes": req.notes,
        "created_at": now_iso,
        "updated_at": now_iso
    }
    task_repo.insert_task(task_data)
    task = task_repo.get_task(task_id)
    return {**task, **calculate_deadline_status(task)} if task else task_data


@app.get("/api/tasks/{task_id}")
def get_task_detail(task_id: str):
    task = task_repo.get_task(task_id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Task '{task_id}' not found."}
        )
    return {**task, **calculate_deadline_status(task)}


@app.patch("/api/tasks/{task_id}")
def update_task(task_id: str, req: TaskUpdateRequest):
    task = task_repo.get_task(task_id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Task '{task_id}' not found."}
        )

    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    updated = task_repo.update_task(task_id, updates)
    return {**updated, **calculate_deadline_status(updated)} if updated else updated


@app.post("/api/tasks/{task_id}/confirm")
def confirm_task(task_id: str):
    task = task_repo.get_task(task_id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Task '{task_id}' not found."}
        )

    updated = task_repo.update_task(task_id, {
        "status": "confirmed",
        "requires_review": 0
    })
    return {**updated, **calculate_deadline_status(updated)} if updated else updated


@app.post("/api/tasks/{task_id}/complete")
def complete_task(task_id: str):
    task = task_repo.get_task(task_id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Task '{task_id}' not found."}
        )

    updated = task_repo.update_task(task_id, {
        "status": "completed"
    })
    return {**updated, **calculate_deadline_status(updated)} if updated else updated


@app.post("/api/tasks/{task_id}/dismiss")
def dismiss_task(task_id: str):
    task = task_repo.get_task(task_id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Task '{task_id}' not found."}
        )

    updated = task_repo.update_task(task_id, {
        "status": "dismissed"
    })
    return {**updated, **calculate_deadline_status(updated)} if updated else updated


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: str):
    success = task_repo.delete_task(task_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Task '{task_id}' not found."}
        )
    return {
        "success": True,
        "deleted_id": task_id,
        "message": "Task deleted successfully."
    }


# --- Evidence-Backed Daily Briefing Endpoint ---
@app.get("/api/briefing")
def get_daily_briefing():
    """Generate an honest, evidence-backed daily briefing synthesized from persisted tasks."""
    return extraction_service.generate_daily_briefing()


# --- Cross-Document Intelligence Endpoints ---
class CrossDocAnalysisRequest(BaseModel):
    document_ids: list[str] = Field(..., description="List of 2 or more document IDs to analyze together")
    force_refresh: bool = Field(default=False, description="Whether to re-run analysis if already analyzed")
    model: str = Field(default=DEFAULT_MODEL, description="Local model identifier")


@app.post("/api/analyses/cross-document", response_model=CrossDocAnalysisResult)
async def create_cross_document_analysis(req: CrossDocAnalysisRequest):
    """Analyze multiple uploaded documents together for relationships, discrepancies, and conflicts."""
    try:
        result = await cross_doc_service.analyze_documents(
            document_ids=req.document_ids,
            model=req.model,
            force_refresh=req.force_refresh
        )
        return result
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Bad Request", "message": str(e)}
        )
    except OllamaConnectionError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "Ollama Unavailable", "message": str(e)}
        )
    except OllamaModelNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Model Not Found", "message": str(e)}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Analysis Failed", "message": str(e)}
        )


@app.get("/api/analyses/cross-document")
def list_cross_document_analyses(limit: int = 20):
    """List recent cross-document analyses."""
    return {"analyses": analysis_repo.list_analyses(limit=limit)}


@app.get("/api/analyses/cross-document/{analysis_id}")
def get_cross_document_analysis(analysis_id: str):
    """Retrieve details of a specific cross-document analysis."""
    analysis = analysis_repo.get_analysis(analysis_id)
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Analysis '{analysis_id}' not found."}
        )
    return analysis


@app.delete("/api/analyses/cross-document/{analysis_id}")
def delete_cross_document_analysis(analysis_id: str):
    """Delete a cross-document analysis record."""
    success = analysis_repo.delete_analysis(analysis_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Analysis '{analysis_id}' not found."}
        )
    return {
        "success": True,
        "deleted_id": analysis_id,
        "message": "Analysis deleted successfully."
    }


# --- Ask SlothOS & Conversation Endpoints ---

@app.post("/api/ask", response_model=AskResponse)
async def ask_slothos(req: AskRequest):
    """Evidence-grounded local Q&A over documents, tasks, and analyses."""
    try:
        result = await ask_service.ask(req)
        return result
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Bad Request", "message": str(e)}
        )
    except OllamaConnectionError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "Ollama Unavailable", "message": str(e)}
        )
    except OllamaModelNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Model Not Found", "message": str(e)}
        )
    except OllamaTimeoutError as e:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"error": "Inference Timeout", "message": str(e)}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Ask Failed", "message": str(e)}
        )


@app.get("/api/conversations")
def list_conversations(limit: int = 50):
    """List recent Ask SlothOS conversations."""
    return {"conversations": conv_repo.list_conversations(limit=limit)}


@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: str):
    """Get conversation metadata and its messages."""
    conv = conv_repo.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Conversation '{conversation_id}' not found."}
        )
    messages = conv_repo.get_messages(conversation_id)
    return {
        "conversation": conv,
        "messages": messages
    }


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: str):
    """Delete a conversation and all its messages. Documents and tasks are unaffected."""
    success = conv_repo.delete_conversation(conversation_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found", "message": f"Conversation '{conversation_id}' not found."}
        )
    return {
        "success": True,
        "deleted_id": conversation_id,
        "message": "Conversation deleted successfully."
    }


# --- Graphify Knowledge Graph Endpoints ---
@app.post("/api/graph/build")
def build_knowledge_graph():
    success = graphify_service.build_graph()
    if not success:
        raise HTTPException(status_code=500, detail="Failed to build knowledge graph.")
    return {"message": "Knowledge graph built successfully."}


@app.get("/api/graph/view")
def view_knowledge_graph():
    path = os.path.join(graphify_service.graph_dir, "graph.html")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Graph not built yet. Click Build Graph first.")
    with open(path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


