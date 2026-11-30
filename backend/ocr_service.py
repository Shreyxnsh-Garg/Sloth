"""Local OCR Service for SlothOS.

Provides strictly local, on-device text recognition from images (JPEG, PNG, WebP)
with zero cloud transmission.

Supported Engines:
1. Apple Silicon Native Vision OCR (via backend/bin/vision_ocr, using macOS VNRecognizeTextRequest)
2. Tesseract OCR (via pytesseract, when tesseract binary is installed in PATH)
"""

import os
import shutil
import subprocess
import tempfile
from typing import Any
from PIL import Image, ImageOps, UnidentifiedImageError

# Limit max image pixels to defend against decompression bombs (25 megapixels)
MAX_IMAGE_PIXELS = 25_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

MAX_DIMENSION = 10_000

# Path to local compiled Apple Vision OCR tool
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
VISION_OCR_BIN = os.path.join(CURRENT_DIR, "bin", "vision_ocr")

# Register pillow-heif opener if available
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
    HEIF_AVAILABLE = True
except ImportError:
    HEIF_AVAILABLE = False


class OCRError(Exception):
    """Base exception for OCR processing failures."""
    pass


class OCRUnavailableError(OCRError):
    """Raised when no local OCR tool is installed or available."""
    pass


def get_ocr_engine_info() -> dict[str, Any]:
    """Inspect and return the availability of local OCR engines."""
    # 1. Check for Apple Silicon native Vision OCR binary
    if os.path.exists(VISION_OCR_BIN) and os.access(VISION_OCR_BIN, os.X_OK):
        return {
            "available": True,
            "engine": "apple_vision",
            "details": "macOS Native Vision Framework (VNRecognizeTextRequest on Neural Engine)",
            "heif_supported": HEIF_AVAILABLE,
            "instructions": None
        }

    # 2. Check for Tesseract via pytesseract / system PATH
    tesseract_path = shutil.which("tesseract")
    if tesseract_path:
        try:
            import pytesseract
            ver = str(pytesseract.get_tesseract_version())
            return {
                "available": True,
                "engine": "tesseract",
                "details": f"Tesseract OCR v{ver} at {tesseract_path}",
                "heif_supported": HEIF_AVAILABLE,
                "instructions": None
            }
        except Exception as e:
            pass

    # 3. Neither engine is available
    return {
        "available": False,
        "engine": "none",
        "details": "No local OCR engine found.",
        "instructions": (
            "Local OCR requires either macOS Apple Silicon native Vision OCR or Tesseract. "
            "To install Tesseract locally: run `brew install tesseract` (macOS) or "
            "`sudo apt-get install tesseract-ocr` (Linux). Zero cloud fallback is permitted."
        )
    }


def extract_text_from_image(
    image_bytes: bytes,
    file_type: str = "png"
) -> str:
    """Extract readable text from image bytes using local OCR.

    Handles:
    - Image validation & corrupt byte checks
    - Decompression bomb defense
    - EXIF orientation transposition for phone/camera photos
    - Graceful empty OCR handling
    """
    if not image_bytes or len(image_bytes) == 0:
        return ""

    norm_type = file_type.lower().strip()
    if norm_type in ("heic", "heif") and not HEIF_AVAILABLE:
        raise OCRUnavailableError(
            "HEIC/HEIF image decoding requires 'pillow-heif'. "
            "Please install it using: pip install pillow-heif"
        )

    # Open and verify image structure using Pillow
    try:
        import io
        stream = io.BytesIO(image_bytes)
        img = Image.open(stream)
        img.verify()
    except (UnidentifiedImageError, Exception) as e:
        raise OCRError(f"Corrupt or unreadable image file: {e}") from e

    # Re-open for actual processing (Pillow verify() closes or invalidates the stream)
    try:
        stream = io.BytesIO(image_bytes)
        img = Image.open(stream)

        # Dimension checks against resource exhaustion
        width, height = img.size
        if width > MAX_DIMENSION or height > MAX_DIMENSION:
            raise OCRError(
                f"Image dimensions ({width}x{height}) exceed maximum allowed dimension of {MAX_DIMENSION}px."
            )

        # Transpose EXIF orientation (handles rotated iPhone/Android captures)
        try:
            img = ImageOps.exif_transpose(img)
        except Exception:
            # Fall back to untransposed image if EXIF parsing fails
            pass

        # Convert palette/RGBA if needed to RGB for optimal OCR contrast
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        # Fast blank image detection (flat solid color image contains no text)
        gray = img.convert("L")
        extrema = gray.getextrema()
        if extrema[0] == extrema[1]:
            return ""

        # Gentle autocontrast enhancement for faint, faded, or low-contrast document scans
        dynamic_range = extrema[1] - extrema[0]
        if 10 < dynamic_range < 120:
            try:
                img = ImageOps.autocontrast(img, cutoff=0.5)
            except Exception:
                pass

    except Exception as e:
        if isinstance(e, OCRError):
            raise
        raise OCRError(f"Failed to prepare image for OCR: {e}") from e

    # Determine available OCR engine
    ocr_info = get_ocr_engine_info()
    if not ocr_info["available"]:
        raise OCRUnavailableError(ocr_info["instructions"])

    engine = ocr_info["engine"]

    if engine == "apple_vision":
        # Save temporary lossless PNG for Apple Vision CLI
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            img.save(tmp_path, format="PNG")
            result = subprocess.run(
                [VISION_OCR_BIN, tmp_path],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode != 0:
                raise OCRError(f"Apple Vision OCR returned error (code {result.returncode}): {result.stderr.strip()}")
            text = result.stdout.strip()
            return text
        except subprocess.TimeoutExpired:
            raise OCRError("Local OCR processing timed out after 30 seconds.")
        except Exception as e:
            if isinstance(e, OCRError):
                raise
            raise OCRError(f"Apple Vision OCR failed: {e}") from e
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    elif engine == "tesseract":
        try:
            import pytesseract
            text = pytesseract.image_to_string(img)
            return (text or "").strip()
        except Exception as e:
            raise OCRError(f"Tesseract OCR failed: {e}") from e

    else:
        raise OCRUnavailableError(ocr_info["instructions"])
