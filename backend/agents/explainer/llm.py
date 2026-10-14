"""
Minimal client for a local Ollama server (default http://localhost:11434).

Configure with OLLAMA_HOST and DYNAMIVEST_LLM_MODEL. Nothing leaves the machine.
"""

import os
from typing import Dict, List, Optional

import requests

DEFAULT_MODEL = os.getenv("DYNAMIVEST_LLM_MODEL", "qwen2.5:3b")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")


class OllamaClient:
    def __init__(self, model: str = DEFAULT_MODEL, host: str = OLLAMA_HOST, timeout: int = 180):
        self.model, self.host, self.timeout = model, host.rstrip("/"), timeout

    def available(self) -> bool:
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=3)
            return r.ok and any(m.get("name", "").startswith(self.model.split(":")[0]) for m in r.json().get("models", []))
        except Exception:
            return False

    def chat(self, messages: List[Dict[str, str]], temperature: float = 0.1, num_ctx: int = 8192,
             json_format: bool = False, max_tokens: Optional[int] = 900) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_ctx": num_ctx, "num_predict": max_tokens, "seed": 7},
        }
        if json_format:
            payload["format"] = "json"
        r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
        r.raise_for_status()
        return r.json()["message"]["content"]
