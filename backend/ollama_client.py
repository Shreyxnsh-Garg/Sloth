"""Ollama API client for local Gemma inference in SlothOS.

Ensures strictly local communication (default http://localhost:11434).
Zero remote/cloud API fallbacks.
"""

from typing import Any
import os
import httpx

DEFAULT_OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "gemma2:2b")
HEALTH_TIMEOUT_SECONDS = 5.0
GENERATE_TIMEOUT_SECONDS = 60.0


class OllamaError(Exception):
    """Base exception for Ollama client errors."""
    pass


class OllamaConnectionError(OllamaError):
    """Raised when Ollama runtime cannot be reached."""
    pass


class OllamaModelNotFoundError(OllamaError):
    """Raised when the specified model is not installed in Ollama."""
    pass


class OllamaTimeoutError(OllamaError):
    """Raised when Ollama inference times out."""
    pass


class OllamaClient:
    def __init__(self, base_url: str = DEFAULT_OLLAMA_BASE_URL):
        self.base_url = base_url.rstrip("/")

    async def get_status(self, target_model: str = DEFAULT_MODEL) -> dict[str, Any]:
        """Check Ollama runtime connectivity and availability of target model."""
        url = f"{self.base_url}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=HEALTH_TIMEOUT_SECONDS) as client:
                res = await client.get(url)
                if res.status_code != 200:
                    return {
                        "runtime_reachable": False,
                        "base_url": self.base_url,
                        "target_model": target_model,
                        "model_available": False,
                        "installed_models": [],
                        "error": f"Ollama returned HTTP {res.status_code}",
                        "instructions": "Ensure Ollama service is running using `ollama serve`."
                    }

                data = res.json()
                models_list = data.get("models", [])
                installed_names = [m.get("name", "") for m in models_list]

                # Match by exact name or prefix (e.g. 'gemma2:2b' matching 'gemma2:2b:latest' or vice-versa)
                matched_model = None
                for m in models_list:
                    name = m.get("name", "")
                    if name == target_model or name.startswith(f"{target_model}:") or target_model.startswith(f"{name}:"):
                        matched_model = m
                        break

                model_available = matched_model is not None
                instructions = None
                if not model_available:
                    instructions = f"Model '{target_model}' is not installed. Run `ollama pull {target_model}`."

                return {
                    "runtime_reachable": True,
                    "base_url": self.base_url,
                    "target_model": target_model,
                    "model_available": model_available,
                    "installed_models": installed_names,
                    "details": matched_model.get("details") if matched_model else None,
                    "instructions": instructions
                }
        except httpx.ConnectError:
            return {
                "runtime_reachable": False,
                "base_url": self.base_url,
                "target_model": target_model,
                "model_available": False,
                "installed_models": [],
                "error": "Connection refused. Ollama is not running on localhost:11434.",
                "instructions": "Start Ollama using the desktop application or run `ollama serve`."
            }
        except httpx.TimeoutException:
            return {
                "runtime_reachable": False,
                "base_url": self.base_url,
                "target_model": target_model,
                "model_available": False,
                "installed_models": [],
                "error": "Timed out connecting to Ollama.",
                "instructions": "Verify that Ollama is responding on localhost:11434."
            }
        except Exception as e:
            return {
                "runtime_reachable": False,
                "base_url": self.base_url,
                "target_model": target_model,
                "model_available": False,
                "installed_models": [],
                "error": str(e),
                "instructions": "Inspect Ollama logs to ensure local service health."
            }

    async def generate(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        system: str | None = None,
        timeout: float = GENERATE_TIMEOUT_SECONDS
    ) -> dict[str, Any]:
        """Send inference prompt to Ollama and return genuine response."""
        url = f"{self.base_url}/api/generate"
        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.2,  # Low temperature for deterministic life-admin reasoning
            }
        }
        if system:
            payload["system"] = system

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                res = await client.post(url, json=payload)
                if res.status_code == 404:
                    raise OllamaModelNotFoundError(
                        f"Model '{model}' not found in Ollama. Run `ollama pull {model}`."
                    )
                if res.status_code != 200:
                    raise OllamaError(
                        f"Ollama returned HTTP {res.status_code}: {res.text}"
                    )

                data = res.json()
                total_duration = data.get("total_duration", 0)
                eval_duration = data.get("eval_duration", 0)
                eval_count = data.get("eval_count", 0)
                eval_rate_tok_per_sec = (
                    round((eval_count / (eval_duration / 1e9)), 1)
                    if eval_duration > 0 and eval_count > 0
                    else None
                )

                return {
                    "response": data.get("response", "").strip(),
                    "model": data.get("model", model),
                    "done": data.get("done", True),
                    "total_duration_ms": round(total_duration / 1e6, 2),
                    "prompt_eval_count": data.get("prompt_eval_count", 0),
                    "eval_count": eval_count,
                    "eval_rate_tok_per_sec": eval_rate_tok_per_sec
                }
        except httpx.ConnectError as e:
            raise OllamaConnectionError(
                f"Cannot connect to Ollama at {self.base_url}. Ensure it is running (`ollama serve`)."
            ) from e
        except httpx.TimeoutException as e:
            raise OllamaTimeoutError(
                f"Inference request timed out after {timeout} seconds."
            ) from e
        except OllamaError:
            raise
        except Exception as e:
            raise OllamaError(f"Unexpected error communicating with Ollama: {e}") from e
