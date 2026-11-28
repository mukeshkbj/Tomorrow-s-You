"""Thin wrappers around the Parallel APIs used by Tomorrow's You.

Endpoints (from docs.parallel.ai):
  POST /v1/search            web search, LLM-ready excerpts
  POST /v1/shopping/search   products with prices
  POST /v1/places/search     places with opening hours
  POST /v1/decisions         web-grounded probabilities ("noul" questions)
  POST /v1/responses         OpenAI-compatible answer engine (model "parallel")
  POST /v1/extract           page excerpts for a pasted link
"""
import os

import requests

BASE = "https://api.parallel.ai/v1"


def _key():
    key = os.environ.get("PARALLEL_API_KEY")
    if not key:
        raise RuntimeError("PARALLEL_API_KEY is not set (put it in .env)")
    return key


def _post(path, body, timeout=60, bearer=False):
    headers = {"Content-Type": "application/json"}
    if bearer:
        headers["Authorization"] = f"Bearer {_key()}"
    else:
        headers["x-api-key"] = _key()
    r = requests.post(f"{BASE}{path}", json=body, headers=headers, timeout=timeout)
    if r.status_code >= 400:
        raise RuntimeError(f"Parallel {path} failed {r.status_code}: {r.text[:500]}")
    return r.json()


def search(objective, queries, max_results=5, mode="fast"):
    data = _post("/search", {
        "objective": objective,
        "search_queries": queries,
        "mode": mode,
        "advanced_settings": {"max_results": max_results},
    })
    return [
        {
            "title": res.get("title"),
            "url": res.get("url"),
            "date": res.get("publish_date"),
            "excerpt": " ".join(res.get("excerpts") or [])[:800],
        }
        for res in data.get("results", [])
    ]


def shopping(query, location="gb", max_results=5):
    data = _post("/shopping/search", {
        "search_queries": [query],
        "advanced_settings": {"location": location, "max_results": max_results},
    })
    return data.get("results", [])


def places(query, location, max_results=1):
    data = _post("/places/search", {
        "query": query,
        "location": location,
        "advanced_settings": {"max_results": max_results},
    })
    return data.get("results", [])


def decide(state, questions):
    """questions: {name: instruction}. Returns {name: probability or None}, citations."""
    body = {
        "state": state,
        "questions": {
            name: {"type": "noul", "instructions": text}
            for name, text in questions.items()
        },
    }
    data = _post("/decisions", body, timeout=90)
    out = {}
    for name, ans in (data.get("answers") or {}).items():
        out[name] = ans.get("noul") if ans.get("type") == "noul" else None
    return out, data.get("citations", [])


def respond(prompt, effort="low"):
    data = _post("/responses", {
        "model": "parallel",
        "input": prompt,
        "reasoning": {"effort": effort},
    }, timeout=120, bearer=True)
    if data.get("output_text"):
        return data["output_text"]
    # Walk output[] for the message item (raw HTTP has no convenience accessor).
    parts = []
    for item in data.get("output", []):
        if item.get("type") == "message":
            for c in item.get("content", []):
                if c.get("text"):
                    parts.append(c["text"])
    return "\n".join(parts).strip()


def extract(urls, objective):
    data = _post("/extract", {"urls": urls, "objective": objective}, timeout=90)
    return [
        {"url": res.get("url"), "title": res.get("title"),
         "excerpt": " ".join(res.get("excerpts") or [])[:1200]}
        for res in data.get("results", [])
    ]

