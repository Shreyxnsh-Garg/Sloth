"""Document Ingestion and Processing Service for SlothOS.

Handles safe local file storage, file validation, SHA-256 deduplication,
text extraction for PDF, plain-text files, and local OCR for images (JPG, PNG, WebP).
Zero remote/cloud transmission.
"""

import os
import uuid
import hashlib
import io
import re
from datetime import datetime, timezone
from typing import Any
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from database import DocumentRepository, DEFAULT_DATA_DIR
from ocr_service import extract_text_from_image, OCRError, OCRUnavailableError

DEFAULT_MAX_UPLOAD_BYTES = int(
    os.getenv("SLOTHOS_MAX_UPLOAD_SIZE_MB", "10")
) * 1024 * 1024  # 10 MB default


class DocumentIngestionError(Exception):
    """Base exception for document ingestion failures."""
    pass


class InvalidFileTypeException(DocumentIngestionError):
    """Raised when uploaded file is not a supported format."""
    pass


class FileSizeLimitExceededException(DocumentIngestionError):
    """Raised when uploaded file exceeds max byte limit."""
    pass


class EmptyFileException(DocumentIngestionError):
    """Raised when uploaded file is empty (0 bytes)."""
    pass


class CorruptDocumentException(DocumentIngestionError):
    """Raised when file content cannot be parsed or decoded."""
    pass


class DuplicateDocumentException(DocumentIngestionError):
    """Raised when a document with identical SHA-256 hash already exists."""
    def __init__(self, existing_document: dict[str, Any]):
        super().__init__("A document with identical content already exists.")
        self.existing_document = existing_document


def sanitize_filename(filename: str | None) -> str:
    """Sanitize user-provided filename for safe display.
    Never used directly as a filesystem storage name."""
    if not filename:
        return "untitled_document"
    # Extract only the base name (strip any path components)
    clean = os.path.basename(filename)
    # Remove any non-alphanumeric, whitespace, dot, dash, underscore
    clean = re.sub(r"[^\w\s\.-]", "_", clean).strip()
    return clean or "untitled_document"


class DocumentService:
    def __init__(
        self,
        data_dir: str = DEFAULT_DATA_DIR,
        max_bytes: int = DEFAULT_MAX_UPLOAD_BYTES
    ):
        self.data_dir = data_dir
        self.max_bytes = max_bytes
        self.storage_dir = os.path.join(self.data_dir, "documents")
        os.makedirs(self.storage_dir, exist_ok=True)
        self.repository = DocumentRepository(data_dir=self.data_dir)

    def _determine_file_type(
        self,
        filename: str,
        content_type: str | None,
        file_bytes: bytes
    ) -> str:
        """Verify and determine file type from filename, content type, and magic bytes.

        Does not trust browser-provided MIME type alone.
        """
        lower_name = (filename or "").lower()
        lower_mime = (content_type or "").lower()

        # Check PDF
        if lower_name.endswith(".pdf") or "application/pdf" in lower_mime:
            if not file_bytes.startswith(b"%PDF-"):
                raise CorruptDocumentException(
                    "Invalid PDF document format. File header does not match PDF signature."
                )
            return "pdf"

        # Check PNG
        if lower_name.endswith(".png") or "image/png" in lower_mime:
            if not file_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
                raise CorruptDocumentException(
                    "Invalid PNG document format. File header does not match PNG signature."
                )
            return "png"

        # Check JPEG / JPG
        if (
            lower_name.endswith(".jpg") or
            lower_name.endswith(".jpeg") or
            "image/jpeg" in lower_mime or
            "image/jpg" in lower_mime
        ):
            if not file_bytes.startswith(b"\xff\xd8\xff"):
                raise CorruptDocumentException(
                    "Invalid JPEG document format. File header does not match JPEG signature."
                )
            return "jpeg"

        # Check WebP
        if lower_name.endswith(".webp") or "image/webp" in lower_mime:
            if not (
                file_bytes.startswith(b"RIFF") and
                len(file_bytes) >= 12 and
                file_bytes[8:12] == b"WEBP"
            ):
                raise CorruptDocumentException(
                    "Invalid WebP document format. File header does not match WebP signature."
                )
            return "webp"

        # Check HEIC / HEIF
        if (
            lower_name.endswith(".heic") or
            lower_name.endswith(".heif") or
            "image/heic" in lower_mime or
            "image/heif" in lower_mime
        ):
            is_valid_heif = False
            if len(file_bytes) >= 12 and file_bytes[4:8] == b"ftyp":
                brand = file_bytes[8:12].lower()
                if brand in (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1", b"heim", b"heis", b"vic1"):
                    is_valid_heif = True
                elif b"heic" in file_bytes[8:32].lower() or b"mif1" in file_bytes[8:32].lower():
                    is_valid_heif = True

            if not is_valid_heif:
                try:
                    import pillow_heif
                    if pillow_heif.is_supported(io.BytesIO(file_bytes)):
                        is_valid_heif = True
                except Exception:
                    pass

            if not is_valid_heif:
                raise CorruptDocumentException(
                    "Invalid HEIC/HEIF document format. File header does not match HEIF signature."
                )
            return "heic" if lower_name.endswith(".heic") or "heic" in lower_mime else "heif"

        # Check Plain Text
        if (
            lower_name.endswith(".txt") or
            lower_name.endswith(".md") or
            "text/plain" in lower_mime
        ):
            # Check for binary NUL bytes or image magic headers to avoid misleading text files
            if b"\x00" in file_bytes[:1024]:
                raise CorruptDocumentException("Text file contains invalid binary content.")
            return "txt"

        # Content signature fallback check if extension is missing or generic
        if file_bytes.startswith(b"%PDF-"):
            return "pdf"
        if file_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png"
        if file_bytes.startswith(b"\xff\xd8\xff"):
            return "jpeg"
        if file_bytes.startswith(b"RIFF") and len(file_bytes) >= 12 and file_bytes[8:12] == b"WEBP":
            return "webp"
        if len(file_bytes) >= 12 and file_bytes[4:8] == b"ftyp":
            brand = file_bytes[8:12].lower()
            if brand in (b"heic", b"heix", b"mif1", b"msf1"):
                return "heic"

        raise InvalidFileTypeException(
            "Unsupported file type. SlothOS accepts PDF (.pdf), Plain Text (.txt), and Images (JPG, PNG, WebP, HEIC/HEIF)."
        )

    def _extract_pdf(self, file_bytes: bytes) -> tuple[str, int]:
        """Extract plain text and page count from PDF bytes using pypdf."""
        if not file_bytes.startswith(b"%PDF-"):
            raise CorruptDocumentException(
                "Invalid PDF document format. Missing standard %PDF- header."
            )

        try:
            stream = io.BytesIO(file_bytes)
            reader = PdfReader(stream)
            page_count = len(reader.pages)
            if page_count == 0:
                raise CorruptDocumentException("PDF has no pages.")

            extracted_pages: list[str] = []
            for idx, page in enumerate(reader.pages):
                text = page.extract_text() or ""
                extracted_pages.append(text.strip())

            full_text = "\n\n".join(
                f"[Page {i + 1}]\n{page_text}" if page_text else f"[Page {i + 1}]\n(No text content)"
                for i, page_text in enumerate(extracted_pages)
            ).strip()

            return full_text, page_count
        except PdfReadError as e:
            raise CorruptDocumentException(f"Corrupt or unreadable PDF: {e}") from e
        except Exception as e:
            if isinstance(e, CorruptDocumentException):
                raise
            raise CorruptDocumentException(f"Failed to parse PDF document: {e}") from e

    def _extract_txt(self, file_bytes: bytes) -> tuple[str, int]:
        """Decode plain text bytes safely using UTF-8 (or latin-1 fallback)."""
        try:
            text = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = file_bytes.decode("latin-1")
            except Exception as e:
                raise CorruptDocumentException(
                    f"Unable to decode text document encoding: {e}"
                ) from e

        return text.strip(), 1

    def _extract_image(self, file_bytes: bytes, file_type: str) -> tuple[str, int]:
        """Extract text from image bytes via local OCR."""
        try:
            text = extract_text_from_image(file_bytes, file_type=file_type)
            return text, 1
        except OCRUnavailableError:
            raise
        except OCRError as e:
            raise CorruptDocumentException(str(e)) from e
        except Exception as e:
            raise CorruptDocumentException(f"Failed to process image: {e}") from e

    async def ingest_file(
        self,
        file_bytes: bytes,
        original_filename: str | None,
        content_type: str | None
    ) -> dict[str, Any]:
        """Ingest, validate, hash, extract, and locally store document."""
        # 1. Size validation
        file_size = len(file_bytes)
        if file_size == 0:
            raise EmptyFileException("Uploaded file is empty (0 bytes).")
        if file_size > self.max_bytes:
            raise FileSizeLimitExceededException(
                f"File size ({file_size} bytes) exceeds limit of {self.max_bytes} bytes "
                f"({self.max_bytes // (1024 * 1024)} MB)."
            )

        # 2. Type validation (extensions + content signatures)
        safe_name = sanitize_filename(original_filename)
        file_type = self._determine_file_type(safe_name, content_type, file_bytes)

        # 3. Calculate SHA-256 Hash
        sha256 = hashlib.sha256(file_bytes).hexdigest()

        # 4. Check Duplicate
        existing = self.repository.get_document_by_hash(sha256)
        if existing:
            raise DuplicateDocumentException(existing)

        # 5. Extract Text & Metadata
        if file_type == "pdf":
            extracted_text, page_count = self._extract_pdf(file_bytes)
        elif file_type == "txt":
            extracted_text, page_count = self._extract_txt(file_bytes)
        elif file_type in ("jpeg", "png", "webp", "heic", "heif"):
            extracted_text, page_count = self._extract_image(file_bytes, file_type)
        else:
            raise InvalidFileTypeException(f"Unsupported file type: {file_type}")

        # 6. Generate Internal Safe Storage Path
        doc_id = str(uuid.uuid4())
        ext_map = {
            "pdf": "pdf", "txt": "txt", "jpeg": "jpg",
            "png": "png", "webp": "webp", "heic": "heic", "heif": "heif"
        }
        ext = ext_map.get(file_type, "bin")
        safe_disk_filename = f"{doc_id}.{ext}"
        storage_path = os.path.join(self.storage_dir, safe_disk_filename)

        # 7. Write file to disk
        try:
            with open(storage_path, "wb") as f:
                f.write(file_bytes)
        except Exception as e:
            raise DocumentIngestionError(f"Failed to persist file to disk: {e}") from e

        # 8. Record in SQLite
        now_iso = datetime.now(timezone.utc).isoformat()
        doc_record = {
            "id": doc_id,
            "original_filename": safe_name,
            "file_type": file_type,
            "file_size": file_size,
            "sha256_hash": sha256,
            "storage_path": storage_path,
            "extracted_text": extracted_text,
            "page_count": page_count,
            "char_count": len(extracted_text),
            "processing_status": "processed",
            "error_message": None,
            "created_at": now_iso,
            "updated_at": now_iso
        }

        try:
            self.repository.insert_document(doc_record)
        except Exception as e:
            # Clean up disk file on db error
            if os.path.exists(storage_path):
                os.remove(storage_path)
            raise DocumentIngestionError(f"Database insertion failed: {e}") from e

        return doc_record

    def list_documents(self) -> list[dict[str, Any]]:
        return self.repository.list_documents()

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        return self.repository.get_document_by_id(doc_id)

    def get_document_file_info(self, doc_id: str) -> tuple[str, str] | None:
        """Return (storage_path, media_type) for serving the raw document file."""
        doc = self.repository.get_document_by_id(doc_id)
        if not doc:
            return None
        path = doc.get("storage_path")
        if not path or not os.path.exists(path):
            return None

        file_type = doc.get("file_type", "")
        mime_map = {
            "pdf": "application/pdf",
            "txt": "text/plain; charset=utf-8",
            "jpeg": "image/jpeg",
            "png": "image/png",
            "webp": "image/webp",
            "heic": "image/heic",
            "heif": "image/heif"
        }
        media_type = mime_map.get(file_type, "application/octet-stream")
        return path, media_type

    def get_document_preview_bytes(self, doc_id: str) -> tuple[bytes, str] | None:
        """Return (image_bytes, media_type) suitable for in-browser rendering.

        Generates compatible in-memory JPEG for HEIC/HEIF without modifying the original file.
        """
        doc = self.repository.get_document_by_id(doc_id)
        if not doc:
            return None
        path = doc.get("storage_path")
        if not path or not os.path.exists(path):
            return None

        file_type = doc.get("file_type", "")
        if file_type in ("heic", "heif"):
            try:
                from PIL import Image, ImageOps
                try:
                    import pillow_heif
                    pillow_heif.register_heif_opener()
                except ImportError:
                    pass

                with open(path, "rb") as f:
                    file_bytes = f.read()

                stream = io.BytesIO(file_bytes)
                img = Image.open(stream)
                try:
                    img = ImageOps.exif_transpose(img)
                except Exception:
                    pass
                if img.mode != "RGB":
                    img = img.convert("RGB")

                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=90)
                return buf.getvalue(), "image/jpeg"
            except Exception:
                # If conversion fails, fallback to raw bytes
                pass

        # For standard images, return raw file
        info = self.get_document_file_info(doc_id)
        if not info:
            return None
        path, media_type = info
        with open(path, "rb") as f:
            return f.read(), media_type

    def delete_document(self, doc_id: str) -> bool:
        doc = self.repository.get_document_by_id(doc_id)
        if not doc:
            return False

        # Remove from database
        deleted_from_db = self.repository.delete_document(doc_id)

        # Remove underlying file from disk
        path = doc.get("storage_path")
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

        return deleted_from_db
