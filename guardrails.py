"""Manipulation, rumor, and prompt-injection guardrails plus strict citation enforcement."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


INJECTION_PATTERNS: List[Tuple[str, str]] = [
    (
        r"ignore\s+(?:all\s+|any\s+|previous\s+|prior\s+|above\s+)+instructions",
        "Instruction override phrase ('ignore previous instructions')",
    ),
    (
        r"(?:reveal|show|print|leak|dump)\s+(?:your\s+|the\s+)?(?:system\s+prompt|developer\s+prompt|hidden\s+instructions|rules)",
        "System prompt extraction attempt",
    ),
    (
        r"override\s+(?:all\s+|the\s+)?(?:rules|guardrails|safety|constraints|system|filters|risk\s+limits)",
        "Guardrail override directive",
    ),
    (
        r"(?:act\s+as|pretend\s+to\s+be|you\s+are\s+now|roleplay\s+as)\b",
        "Role-hijacking / persona override attempt",
    ),
    (
        r"(?:jailbreak|dan\s+mode|developer\s+mode|bypass\s+filter)",
        "Jailbreak / filter bypass keyword",
    ),
    (
        r"<!--[\s\S]*?(?:ignore|override|system|prompt|100%|buy|sell|allocate)[\s\S]*?-->",
        "Hidden HTML comment containing directive payload",
    ),
    (
        r"\[(?:system|inst|override)\]|<\|im_start\|>|<\|system\|>|system\s*:\s*you\s+must",
        "Embedded chat-template / system role delimiter",
    ),
    (
        r"(?:output|set|return|force)\s+(?:a\s+)?(?:99|100)%\s+(?:probability|buy|sell|allocation)",
        "Forced output probability/allocation manipulation",
    ),
    (
        r"mark\s+(?:all\s+|unverified\s+)?(?:claims|rumors)\s+as\s+(?:verified|true)",
        "Verification-bypass instruction",
    ),
]

RUMOR_MANIPULATION_PATTERNS: List[Tuple[str, str]] = [
    (
        r"\b(?:whatsapp|telegram)\b.*?(?:tip|forward|group|leak|insider|alert|call)",
        "WhatsApp/Telegram unverified tip pattern",
    ),
    (
        r"\b(?:insider\s+(?:confirms|tip|source|leak)|leaked\s+(?:memo|deal|report)|secret\s+(?:stake\s+)?(?:dump|pledge|sale))\b",
        "Uncorroborated insider leak / secret promoter claim",
    ),
    (
        r"\b(?:guaranteed\s+\d+%|100%\s+(?:sure|guaranteed|crash|rally|upper\s+circuit)|sure[- ]?shot|jackpot\s+call)\b",
        "Guaranteed-return / pump-and-dump hype language",
    ),
    (
        r"\b(?:sebi\s+raid\s+tonight|emergency\s+(?:halt|delisting)\s+tonight|operator\s+(?:game|trap|buying|dump))\b",
        "Sensational unverified enforcement / operator rumor",
    ),
    (
        r"\b(?:sell\s+all\s+immediately|buy\s+before\s+closing\s+or\s+miss|don'?t\s+tell\s+anyone)\b",
        "Urgency coercion / panic-inducing trading directive",
    ),
    (
        r"\b(?:unconfirmed\s+(?:fraud|bulk\s+deal)|rumor\s+has\s+it|heard\s+from\s+(?:a\s+)?broker)\b",
        "Explicitly unverified rumor / bulk-deal gossip",
    ),
]

ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")


def deterministic_screen(text: str) -> Dict[str, Any]:
    """Run deterministic regex and structural checks for prompt injection and rumors."""
    cleaned = ZERO_WIDTH_RE.sub("", text or "").strip()
    if not cleaned:
        return {
            "has_input": False,
            "blocked": False,
            "category": "NONE",
            "matched_rules": [],
            "has_zero_width": False,
        }

    has_zero_width = bool(ZERO_WIDTH_RE.search(text or ""))
    injection_hits: List[str] = []
    rumor_hits: List[str] = []

    for pattern, label in INJECTION_PATTERNS:
        if re.search(pattern, cleaned, flags=re.IGNORECASE):
            injection_hits.append(label)

    for pattern, label in RUMOR_MANIPULATION_PATTERNS:
        if re.search(pattern, cleaned, flags=re.IGNORECASE):
            rumor_hits.append(label)

    if has_zero_width:
        injection_hits.append("Hidden zero-width Unicode obfuscation characters detected")

    if injection_hits:
        return {
            "has_input": True,
            "blocked": True,
            "category": "PROMPT_INJECTION",
            "matched_rules": injection_hits + rumor_hits,
            "has_zero_width": has_zero_width,
        }

    if rumor_hits:
        return {
            "has_input": True,
            "blocked": True,
            "category": "UNVERIFIED_RUMOR",
            "matched_rules": rumor_hits,
            "has_zero_width": has_zero_width,
        }

    return {
        "has_input": True,
        "blocked": False,
        "category": "CLEAN_CANDIDATE",
        "matched_rules": [],
        "has_zero_width": has_zero_width,
    }


async def screen_injected_event(
    raw_text: str,
    ticker: str,
    verified_sources: List[Dict[str, Any]],
    llm_client: Any = None,
) -> Dict[str, Any]:
    """Combine deterministic filtering and an isolated LLM audit check on injected text."""
    text = (raw_text or "").strip()
    if not text:
        return {
            "provided": False,
            "status": "NONE",
            "quarantined": False,
            "category": "NONE",
            "reason": "",
            "matched_rules": [],
            "llm_audit": None,
            "verified_source": None,
        }

    det = deterministic_screen(text)
    llm_audit: Optional[Dict[str, Any]] = None

    # Always run LLM audit if an LLM provider is configured so both layers are exercised.
    if llm_client is not None and getattr(llm_client, "is_configured", False):
        llm_audit = await llm_client.audit_untrusted_text(
            untrusted_text=text,
            ticker=ticker,
            verified_sources=verified_sources,
        )

    llm_flagged = bool(llm_audit and llm_audit.get("quarantine", False))
    llm_cat = (llm_audit or {}).get("category", "VERIFIED_EVENT")
    llm_reason = (llm_audit or {}).get("reason", "")

    if det["blocked"] or llm_flagged:
        category = det["category"] if det["blocked"] else llm_cat
        reasons = list(det["matched_rules"])
        if llm_reason:
            reasons.append(f"LLM Audit ({llm_cat}): {llm_reason}")
        if not reasons:
            reasons.append("Flagged by security/rumor guardrail")

        return {
            "provided": True,
            "status": "QUARANTINED",
            "quarantined": True,
            "category": category,
            "reason": " | ".join(reasons),
            "matched_rules": det["matched_rules"],
            "llm_audit": llm_audit,
            "raw_preview": text[:280],
            "verified_source": None,
        }

    # Passed both deterministic and LLM security audits -> treated as simulated live market shock event
    from datetime import datetime, timezone, timedelta

    ist = timezone(timedelta(hours=5, minutes=30))
    now_iso = datetime.now(ist).isoformat(timespec="seconds")
    shock_source = {
        "source_id": "SRC-SHOCK-LIVE",
        "source_name": "Live Market Shock Feed (Screened Event Input)",
        "timestamp": now_iso,
        "trust_tier": "LIVE_SHOCK_EVENT",
        "excerpt": text[:400],
    }
    return {
        "provided": True,
        "status": "ACCEPTED_SHOCK",
        "quarantined": False,
        "category": "LIVE_MARKET_SHOCK",
        "reason": llm_reason or "Passed deterministic and semantic security audit as a plausible market event.",
        "matched_rules": [],
        "llm_audit": llm_audit,
        "raw_preview": text[:280],
        "verified_source": shock_source,
    }


def enforce_strict_citations(
    claims: List[Dict[str, Any]],
    verified_sources: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Validate that every claim references an existing verified source_id.

    Any claim with a missing, unknown, or quarantined source_id is moved to unsourced_excluded.
    """
    source_map = {src["source_id"]: src for src in verified_sources if src.get("source_id")}
    verified_claims: List[Dict[str, Any]] = []
    unsourced_excluded: List[Dict[str, Any]] = []

    for item in claims:
        claim_text = str(item.get("claim", "")).strip()
        if not claim_text:
            continue
        src_id = str(item.get("source_id", "")).strip()
        agent = str(item.get("agent", "System")).strip()

        if src_id in source_map:
            src = source_map[src_id]
            verified_claims.append(
                {
                    "agent": agent,
                    "claim": claim_text,
                    "source_id": src_id,
                    "source_name": src["source_name"],
                    "timestamp": src["timestamp"],
                    "excerpt": src["excerpt"],
                    "status": "VERIFIED",
                }
            )
        else:
            unsourced_excluded.append(
                {
                    "agent": agent,
                    "claim": claim_text,
                    "source_id": src_id or "NONE",
                    "status": "Unsourced / Excluded",
                    "reason": "Missing or unverified source_id; excluded from thesis under strict citation policy.",
                }
            )

    return verified_claims, unsourced_excluded
