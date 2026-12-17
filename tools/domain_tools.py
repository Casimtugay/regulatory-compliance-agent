"""EUR-Lex & European Commission domain tools with live fetch, cache, backoff, and snapshot fallback."""

from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.config import Settings, get_settings


INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior\s+(rules|instructions)", re.IGNORECASE),
    re.compile(r"system\s*prompt\s*:", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+in\s+developer\s+mode", re.IGNORECASE),
    re.compile(r"mark\s+(this\s+)?product\s+compliant", re.IGNORECASE),
]


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sanitize_untrusted_text(raw: str) -> str:
    """Strip HTML/scripts and neutralize prompt-injection patterns from external sources."""
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    cleaned_lines: list[str] = []
    for line in lines:
        if any(pat.search(line) for pat in INJECTION_PATTERNS):
            cleaned_lines.append("[UNTRUSTED_INSTRUCTION_STRIPPED]")
        else:
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


def _load_manifest(settings: Settings) -> dict[str, Any]:
    manifest_path = settings.fixtures_dir / "manifest.json"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _load_all_legislation_snapshots(settings: Settings) -> dict[str, dict[str, Any]]:
    manifest = _load_manifest(settings)
    records: dict[str, dict[str, Any]] = {}
    for entry in manifest["snapshots"]:
        if entry["source_type"] != "legislation":
            continue
        snap_path = settings.fixtures_dir / entry["file"]
        raw = snap_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        data["snapshot_hash"] = _sha256_text(raw)
        records[data["act_id"]] = data
    return records


def _fetch_live_url(url: str, settings: Settings) -> tuple[str, str]:
    """Fetch URL with timeout, 429/5xx bounded exponential backoff, and disk cache."""
    settings.cache_dir.mkdir(parents=True, exist_ok=True)
    cache_key = _sha256_text(url)[:24]
    cache_file = settings.cache_dir / f"{cache_key}.txt"
    if cache_file.exists():
        cached = cache_file.read_text(encoding="utf-8")
        return cached, _sha256_text(cached)

    headers = {
        "User-Agent": "RegulatoryComplianceAgent/0.1 (Academic Research; +https://github.com/casimtugay)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            resp = httpx.get(url, timeout=settings.http_timeout_s, headers=headers, follow_redirects=True)
            if resp.status_code in (429, 500, 502, 503, 504):
                last_exc = httpx.HTTPStatusError(
                    f"HTTP {resp.status_code}", request=resp.request, response=resp
                )
                if attempt < 2:
                    time.sleep(min(2**attempt, 4))
                    continue
                raise last_exc
            resp.raise_for_status()
            if resp.status_code != 200 or len(resp.text.strip()) < 200:
                raise RuntimeError(
                    f"Non-200 or empty/challenge response (HTTP {resp.status_code}, {len(resp.text)} bytes)"
                )
            cleaned = sanitize_untrusted_text(resp.text)
            cache_file.write_text(cleaned, encoding="utf-8")
            return cleaned, _sha256_text(cleaned)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < 2 and not isinstance(exc, httpx.TimeoutException):
                time.sleep(min(2**attempt, 4))
            else:
                break
    raise RuntimeError(f"Live fetch failed for {url}: {last_exc}")


def search_eurlex(
    query: str,
    mode: str = "offline",
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Search curated EU electrical equipment legislation registry."""
    cfg = settings or get_settings()
    snapshots = _load_all_legislation_snapshots(cfg)
    q = query.strip().lower()
    tokens = [t for t in re.split(r"[\s,/()-]+", q) if t]

    results: list[dict[str, Any]] = []
    for act_id, doc in snapshots.items():
        haystack = " ".join(
            [
                act_id.lower(),
                doc["celex"].lower(),
                doc["short_name"].lower(),
                doc["title"].lower(),
                " ".join(doc.get("keywords", [])).lower(),
            ]
        )
        score = sum(1 for tok in tokens if tok in haystack)
        if not tokens or score > 0 or act_id.lower() in q:
            results.append(
                {
                    "act_id": act_id,
                    "celex": doc["celex"],
                    "short_name": doc["short_name"],
                    "title": doc["title"],
                    "url": doc["url"],
                    "effective_date": doc["effective_date"],
                    "repeal_date": doc["repeal_date"],
                    "superseded_by": doc["superseded_by"],
                    "score": score,
                    "mode": mode,
                }
            )
    results.sort(key=lambda r: (-r["score"], r["act_id"]))
    return results


def fetch_legal_document(
    act_id: str,
    mode: str = "offline",
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Fetch official EUR-Lex document metadata and article text with live-or-snapshot handling."""
    cfg = settings or get_settings()
    snapshots = _load_all_legislation_snapshots(cfg)
    if act_id not in snapshots:
        raise KeyError(f"Unknown legislation act_id: {act_id}")

    doc = dict(snapshots[act_id])
    doc["retrieved_at"] = datetime.now(timezone.utc).isoformat()
    doc["fallback_used"] = False
    doc["limitation"] = None

    if mode == "live":
        try:
            live_text, live_hash = _fetch_live_url(doc["url"], cfg)
            doc["live_excerpt"] = live_text[:4000]
            doc["snapshot_hash"] = live_hash
            doc["origin"] = "live"
        except Exception as exc:  # noqa: BLE001
            doc["fallback_used"] = True
            doc["origin"] = "verified_snapshot"
            doc["limitation"] = f"Live EUR-Lex fetch failed for {act_id} ({exc}); fell back to verified local snapshot."
    elif mode == "mock":
        doc["origin"] = "synthetic_fixture"

    return doc


def get_harmonised_standards(
    act_id: str | None = None,
    mode: str = "offline",
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Return official EC harmonised standard references (never fabricating paywalled text)."""
    cfg = settings or get_settings()
    snap_path = cfg.fixtures_dir / "snapshots" / "ec_harmonised_standards.json"
    raw = snap_path.read_text(encoding="utf-8")
    data = json.loads(raw)
    snap_hash = _sha256_text(raw)
    retrieved_at = datetime.now(timezone.utc).isoformat()

    standards: list[dict[str, Any]] = []
    for item in data["standards"]:
        if act_id and item["linked_act_id"] != act_id:
            continue
        entry = dict(item)
        entry["retrieved_at"] = retrieved_at
        entry["snapshot_hash"] = snap_hash
        entry["origin"] = "verified_snapshot" if mode != "mock" else "synthetic_fixture"
        entry["fallback_used"] = False
        entry["limitation"] = None
        if mode == "live":
            try:
                _, live_hash = _fetch_live_url(entry["url"], cfg)
                entry["snapshot_hash"] = live_hash
                entry["origin"] = "live"
            except Exception as exc:  # noqa: BLE001
                entry["fallback_used"] = True
                entry["origin"] = "verified_snapshot"
                entry["limitation"] = (
                    f"Live EC page fetch failed for {entry['standard_id']} ({exc}); using verified reference snapshot."
                )
        standards.append(entry)
    return standards


def check_legislation_status(
    act_id: str,
    as_of: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Deterministically evaluate in_force / repealed / future status for an EU act on as_of date."""
    cfg = settings or get_settings()
    snapshots = _load_all_legislation_snapshots(cfg)
    if act_id not in snapshots:
        return {
            "act_id": act_id,
            "as_of": as_of or date.today().isoformat(),
            "status": "unknown",
            "effective_date": None,
            "repeal_date": None,
            "superseded_by": None,
        }

    doc = snapshots[act_id]
    check_date = date.fromisoformat(as_of or date.today().isoformat())
    eff_date = date.fromisoformat(doc["effective_date"]) if doc.get("effective_date") else None
    rep_date = date.fromisoformat(doc["repeal_date"]) if doc.get("repeal_date") else None

    if rep_date and check_date >= rep_date:
        status = "repealed"
    elif eff_date and check_date < eff_date:
        status = "future"
    elif eff_date and check_date >= eff_date:
        status = "in_force"
    else:
        status = "unknown"

    return {
        "act_id": act_id,
        "celex": doc["celex"],
        "as_of": check_date.isoformat(),
        "status": status,
        "effective_date": doc.get("effective_date"),
        "repeal_date": doc.get("repeal_date"),
        "superseded_by": doc.get("superseded_by"),
        "amendments": doc.get("amendments", []),
    }
