import base64
import logging
from time import perf_counter

import httpx
from pydantic import ValidationError

from . import prompts
from .schemas import Recognition
from .settings import Settings

logger = logging.getLogger(__name__)


class ModelError(RuntimeError):
    pass


def recognition_schema(detail: bool) -> dict:
    schema = Recognition.model_json_schema()
    schema["required"] = ["blocked", "products"]
    schema["properties"]["products"]["maxItems"] = 1 if detail else 24
    fields = schema["$defs"]["Card"]
    fields["required"] = [
        "name",
        "price",
        "availability_status",
        "article",
        "description",
        "quantity",
    ]
    return schema


class VisionClient:
    def __init__(self, settings: Settings, transport=None):
        self.settings = settings
        self.transport = transport

    async def recognize(self, image: bytes, detail=False) -> Recognition:
        payload = {
            "model": self.settings.ollama_model,
            "stream": False,
            "think": False,
            "format": recognition_schema(detail),
            "options": {
                "temperature": self.settings.model_temperature,
                "num_predict": 8192,
                "num_ctx": 16384,
            },
            "messages": [
                {
                    "role": "system",
                    "content": prompts.DETAIL if detail else prompts.CATALOG,
                },
                {
                    "role": "user",
                    "content": "Extract the visible product information.",
                    "images": [base64.b64encode(image).decode("ascii")],
                },
            ],
        }
        model_family = self.settings.ollama_model.rsplit("/", 1)[-1].lower()
        if model_family.startswith("qwen3-vl:") and "instruct" not in model_family:
            # The Qwen3-VL thinking renderer can emit reasoning even with think=false.
            payload["messages"].append(
                {"role": "assistant", "content": "<think>\n\n</think>\n\n"}
            )
        async with httpx.AsyncClient(
            timeout=self.settings.model_timeout,
            transport=self.transport,
            trust_env=False,
        ) as client:
            for attempt in range(self.settings.model_retries + 1):
                logger.info(
                    "Sending screenshot to model=%s attempt=%s",
                    self.settings.ollama_model,
                    attempt + 1,
                )
                try:
                    started = perf_counter()
                    response = await client.post(
                        self.settings.ollama_url + "/api/chat", json=payload
                    )
                    logger.info(
                        "Ollama response status=%s elapsed=%.2fs",
                        response.status_code,
                        perf_counter() - started,
                    )
                    if response.status_code == 404:
                        raise ModelError(
                            f"Ollama could not find model {self.settings.ollama_model}. "
                            f"Check /api/tags and run ollama pull {self.settings.ollama_model}."
                        )
                    response.raise_for_status()
                    content = response.json()["message"]["content"]
                    if not isinstance(content, str):
                        raise TypeError("Ollama message content is not text")
                    result = Recognition.model_validate_json(content)
                    if "products" not in result.model_fields_set and not result.blocked:
                        raise ValueError("Ollama response has no products array")
                    logger.info("Model returned %s products", len(result.products))
                    return result
                except (ValidationError, ValueError, KeyError, TypeError) as error:
                    if attempt == self.settings.model_retries:
                        raise ModelError(
                            "Model returned invalid structured JSON"
                        ) from error
                    logger.warning("Invalid model JSON; retrying with the same schema")
                except httpx.TimeoutException as error:
                    raise ModelError("Ollama response timed out") from error
                except httpx.HTTPError as error:
                    raise ModelError(
                        f"Ollama is unavailable or rejected the request: {error}"
                    ) from error
        raise ModelError("Recognition did not complete")
