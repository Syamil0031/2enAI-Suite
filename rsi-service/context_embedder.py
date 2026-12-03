"""Context-aware embedding client for Ollama (nomic-embed-text) with batching, LRU cache, and 60s circuit breaker."""

from __future__ import annotations

import math
import os
import time
from collections import OrderedDict
from typing import Sequence

import httpx

# Use 127.0.0.1 (never 'localhost') to avoid Windows IPv6 (::1) ~2s connection stalls.
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_EMBED_MODEL = "nomic-embed-text"
CIRCUIT_COOLDOWN_SECONDS = 60.0
CACHE_MAXSIZE = 512

_EMBED_TIMEOUT = httpx.Timeout(connect=1.5, read=8.0, write=3.0, pool=1.5)
_HEALTH_TIMEOUT = httpx.Timeout(connect=1.0, read=1.5, write=1.0, pool=1.0)

_cache: OrderedDict[tuple[str, str, str], list[float]] = OrderedDict()
_circuit_open_until: float = 0.0


def get_ollama_base_url() -> str:
    return os.environ.get("RSI_OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL).rstrip("/")


def get_embed_model() -> str:
    return os.environ.get("RSI_EMBED_MODEL", DEFAULT_EMBED_MODEL)


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Pure-Python cosine similarity (zero numpy/torch dependency)."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for a, b in zip(vec_a, vec_b):
        dot += a * b
        norm_a += a * a
        norm_b += b * b
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


def _cache_get(key: tuple[str, str, str]) -> list[float] | None:
    vec = _cache.get(key)
    if vec is not None:
        _cache.move_to_end(key)
    return vec


def _cache_put(key: tuple[str, str, str], vec: list[float]) -> None:
    _cache[key] = vec
    _cache.move_to_end(key)
    while len(_cache) > CACHE_MAXSIZE:
        _cache.popitem(last=False)


def clear_embedding_cache() -> None:
    _cache.clear()


def reset_circuit_breaker() -> None:
    global _circuit_open_until
    _circuit_open_until = 0.0


def is_circuit_open() -> bool:
    return time.monotonic() < _circuit_open_until


def _trip_circuit() -> None:
    global _circuit_open_until
    _circuit_open_until = time.monotonic() + CIRCUIT_COOLDOWN_SECONDS


def get_embeddings_batch(texts: list[str]) -> list[list[float] | None]:
    """
    Embed a batch of texts in a single HTTP request via Ollama `/api/embed`
    (with fallback to `/api/embeddings` ONLY on HTTP 404).
    Uses LRU cache and a 60-second fail-fast circuit breaker.
    """
    global _circuit_open_until

    if not texts:
        return []

    base_url = get_ollama_base_url()
    model = get_embed_model()

    results: list[list[float] | None] = [None] * len(texts)
    missing_indices: list[int] = []
    missing_texts: list[str] = []

    for idx, raw in enumerate(texts):
        cleaned = (raw or "").strip()
        if not cleaned:
            continue
        cached = _cache_get((base_url, model, cleaned))
        if cached is not None:
            results[idx] = cached
        else:
            missing_indices.append(idx)
            missing_texts.append(cleaned)

    if not missing_texts:
        return results

    # 60-second circuit breaker: fail fast (<1ms) when Ollama is known to be unreachable
    if is_circuit_open():
        return results

    try:
        with httpx.Client(timeout=_EMBED_TIMEOUT) as client:
            resp = client.post(
                f"{base_url}/api/embed",
                json={"model": model, "input": missing_texts},
            )
            if resp.status_code == 200:
                data = resp.json()
                embeddings = data.get("embeddings")
                if isinstance(embeddings, list) and len(embeddings) == len(missing_texts):
                    _circuit_open_until = 0.0
                    for idx, txt, emb in zip(missing_indices, missing_texts, embeddings):
                        if isinstance(emb, list) and emb:
                            vec = [float(x) for x in emb]
                            _cache_put((base_url, model, txt), vec)
                            results[idx] = vec
                    return results

            # Fallback to legacy /api/embeddings ONLY on HTTP 404
            if resp.status_code == 404:
                for idx, txt in zip(missing_indices, missing_texts):
                    r2 = client.post(
                        f"{base_url}/api/embeddings",
                        json={"model": model, "prompt": txt},
                    )
                    if r2.status_code == 200:
                        emb = r2.json().get("embedding")
                        if isinstance(emb, list) and emb:
                            _circuit_open_until = 0.0
                            vec = [float(x) for x in emb]
                            _cache_put((base_url, model, txt), vec)
                            results[idx] = vec
                return results

            # Non-200 / non-404 error -> trip circuit breaker
            _trip_circuit()
            return results
    except (httpx.HTTPError, TimeoutError, OSError, ValueError):
        _trip_circuit()
        return results


def get_embedding(text: str) -> list[float] | None:
    """Embed a single text using the batched client (with LRU cache & 60s circuit breaker)."""
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    return get_embeddings_batch([cleaned])[0]


def is_ollama_embeddings_available() -> bool:
    """Lightweight health check for Ollama availability (fail-open, <= 1.5s)."""
    if is_circuit_open():
        return False
    try:
        with httpx.Client(timeout=_HEALTH_TIMEOUT) as client:
            resp = client.get(f"{get_ollama_base_url()}/api/tags")
            return resp.status_code == 200
    except (httpx.HTTPError, TimeoutError, OSError):
        return False
