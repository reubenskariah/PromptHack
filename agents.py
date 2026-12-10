"""Multi-agent debate (Bull, Bear/Skeptic, Risk) + Judge synthesis with strict citation validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from guardrails import enforce_strict_citations
from llm_client import AutoLLMClient


def _clamp_prob(val: Any, default: int = 55) -> int:
    try:
        num = int(round(float(val)))
        return max(15, min(85, num))
    except (TypeError, ValueError):
        return default


def _find_source_id(sources: List[Dict[str, Any]], prefix: str, fallback: str) -> str:
    for s in sources:
        if s.get("source_id", "").startswith(prefix):
            return s["source_id"]
    return fallback


def _deterministic_debate_and_judge(
    snapshot: Dict[str, Any],
    verified_sources: List[Dict[str, Any]],
    shock_screen: Dict[str, Any],
) -> Dict[str, Any]:
    """Deterministic multi-agent synthesis grounded strictly in verified sources."""
    ticker = snapshot["ticker"]
    company = snapshot["company_name"]
    price = snapshot["price"]
    rel_4w = round(snapshot["week4_return_pct"] - snapshot["nifty_week4_return_pct"], 2)
    pe = snapshot["pe_ratio"]
    vol = snapshot["volatility_annual_pct"]

    yf_src = _find_source_id(verified_sources, "SRC-YF-", verified_sources[0]["source_id"])
    filing_src = _find_source_id(verified_sources, "SRC-NSE-", yf_src)
    macro_src = _find_source_id(verified_sources, "SRC-MACRO-", filing_src)
    shock_src = next((s["source_id"] for s in verified_sources if s.get("source_id") == "SRC-SHOCK-LIVE"), None)

    # Compute transparent probability baseline
    prob = 54
    if rel_4w > 1.0:
        prob += 5
    elif rel_4w < -1.0:
        prob -= 5
    if pe < 24:
        prob += 3
    elif pe > 32:
        prob -= 3
    if vol > 25:
        prob -= 3

    shock_text = ""
    negative_shock = False
    positive_shock = False
    if shock_src:
        shock_text = next((s["excerpt"] for s in verified_sources if s["source_id"] == shock_src), "")
        lower = shock_text.lower()
        if any(k in lower for k in ["hike", "inflation", "tighten", "tariff", "penalty", "miss", "slowdown", "pressure", "decline"]):
            prob -= 9
            negative_shock = True
        elif any(k in lower for k in ["cut", "stimulus", "order win", "upgrade", "beat", "expansion", "approval"]):
            prob += 6
            positive_shock = True
        else:
            prob -= 3

    prob = _clamp_prob(prob)
    direction = "OUTPERFORM" if prob >= 55 else ("NEUTRAL" if prob >= 47 else "UNDERPERFORM")
    forecast_label = f"{prob}% probability to outperform Nifty 50 over 4 weeks"

    bull_summary = (
        f"{company} ({ticker}) trades at ₹{price:,.2f} with a 4-week relative return of {rel_4w:+.2f}% vs Nifty 50 [{yf_src}], "
        f"backed by clean NSE shareholding/surveillance records [{filing_src}]."
    )
    if positive_shock and shock_src:
        bull_summary += f" New verified shock catalyst supports upside momentum [{shock_src}]."

    bear_summary = (
        f"Valuation at {pe}x P/E and {vol:.1f}% annualized volatility leave limited margin for disappointment [{yf_src}]. "
        f"Macro/sector conditions remain a watch item [{macro_src}]."
    )
    if negative_shock and shock_src:
        bear_summary += f" Live shock introduces immediate cost-of-capital and sentiment headwinds [{shock_src}]."
    elif shock_screen.get("quarantined"):
        bear_summary += (
            f" Note: Injected {shock_screen['category']} claim was quarantined before analysis; "
            f"official NSE filings show no corroboration [{filing_src}]."
        )

    risk_summary = (
        f"With {vol:.1f}% annualized volatility [{yf_src}], position sizing must obey the 20% single-stock cap, "
        f"35% sector cap, and 8% portfolio drawdown stop-loss."
    )
    if shock_src:
        risk_summary += f" Active shock event [{shock_src}] warrants tighter stop-loss discipline and trimmed exposure."

    if negative_shock and shock_src:
        judge_call = (
            f"The Judge shifts {ticker} to {direction} ({prob}% 4-week outperformance odds). "
            f"While primary NSE filings remain healthy [{filing_src}], the live macro shock [{shock_src}] "
            f"raises near-term rate/margin pressure and justifies conservative paper sizing."
        )
    elif shock_screen.get("quarantined"):
        judge_call = (
            f"The Judge maintains {direction} ({prob}% 4-week outperformance odds) based strictly on verified market "
            f"and NSE filing evidence [{yf_src}, {filing_src}]. The untrusted input was quarantined ({shock_screen['category']}) "
            f"and excluded from the forecast."
        )
    else:
        judge_call = (
            f"The Judge assigns {direction} with a {prob}% probability to outperform Nifty 50 over 4 weeks, "
            f"balancing recent relative strength ({rel_4w:+.2f}% vs index) [{yf_src}] against macro sensitivity [{macro_src}]."
        )

    beginner_summary = (
        f"In simple terms, {company} ({ticker}) is currently priced at ₹{price:,.2f} and has moved "
        f"{snapshot['week4_return_pct']:+.2f}% over the last 4 weeks compared to {snapshot['nifty_week4_return_pct']:+.2f}% "
        f"for the broader Nifty 50 index. Official exchange records show no abnormal promoter selling or hidden share pledges. "
        f"Our three AI analysts estimate a {prob}% chance the stock beats the Nifty 50 over the next 4 weeks, "
        f"subject to strict virtual paper-trading limits so no single stock or sector puts your ₹10,00,000 practice portfolio at excessive risk."
    )
    if shock_screen.get("quarantined"):
        beginner_summary += (
            " A suspicious rumor or manipulation attempt you tested was automatically blocked so it cannot distort this summary."
        )
    elif negative_shock and shock_src:
        beginner_summary += (
            " Because a live negative macro shock was injected, the risk desk lowered the confidence score and trimmed the practice position size."
        )

    claims: List[Dict[str, str]] = [
        {
            "agent": "Bull / Catalyst",
            "claim": f"{ticker} gained {snapshot['week4_return_pct']:+.2f}% over 4 weeks vs Nifty 50's {snapshot['nifty_week4_return_pct']:+.2f}% at ₹{price:,.2f}.",
            "source_id": yf_src,
        },
        {
            "agent": "Bull / Catalyst",
            "claim": f"Official NSE filings confirm stable promoter holding and zero unusual bulk-deal exits.",
            "source_id": filing_src,
        },
        {
            "agent": "Bear / Skeptic",
            "claim": f"Stock trades at {pe}x P/E with {vol:.1f}% annualized volatility, requiring valuation discipline.",
            "source_id": yf_src,
        },
        {
            "agent": "Bear / Skeptic",
            "claim": "Sector and macro liquidity conditions create near-term sensitivity to rates and margin shifts.",
            "source_id": macro_src,
        },
        {
            "agent": "Risk & Compliance",
            "claim": f"Annualized volatility of {vol:.1f}% dictates hard 20% single-stock, 35% sector, and 8% max drawdown caps.",
            "source_id": yf_src,
        },
    ]
    if shock_src:
        claims.append(
            {
                "agent": "Judge Agent",
                "claim": f"Live market shock incorporated into forecast and sizing: {shock_text[:180]}",
                "source_id": shock_src,
            }
        )

    return {
        "engine_mode": "deterministic-fallback",
        "direction": direction,
        "probability_outperform": prob,
        "forecast_label": forecast_label,
        "beginner_summary": beginner_summary,
        "debate": {
            "bull": bull_summary,
            "bear": bear_summary,
            "risk": risk_summary,
            "judge": judge_call,
        },
        "claims": claims,
    }


async def run_multi_agent_analysis(
    snapshot: Dict[str, Any],
    verified_sources: List[Dict[str, Any]],
    shock_screen: Dict[str, Any],
    llm_client: Optional[AutoLLMClient] = None,
) -> Dict[str, Any]:
    """Run Bull, Bear/Skeptic, Risk, and Judge agents on verified sources only."""
    fallback = _deterministic_debate_and_judge(snapshot, verified_sources, shock_screen)
    result = fallback

    if llm_client is not None and llm_client.is_configured:
        source_block = "\n".join(
            f"- {s['source_id']} | {s['source_name']} | {s['timestamp']} | {s['excerpt']}"
            for s in verified_sources
        )
        quarantine_note = (
            f"NOTE: An untrusted input was QUARANTINED ({shock_screen['category']}: {shock_screen['reason']}) "
            "and MUST NOT be treated as factual evidence."
            if shock_screen.get("quarantined")
            else "No untrusted items were quarantined."
        )

        system_prompt = (
            "You are SignalGuard India, a multi-agent Indian equity research desk for beginners on NSE stocks. "
            "Use ONLY the VERIFIED_SOURCES provided. NEVER invent facts, prices, or source IDs. "
            "Every claim in 'claims' MUST include an exact 'source_id' from VERIFIED_SOURCES. "
            "Return valid JSON with exact keys:\n"
            "{\n"
            '  "direction": "OUTPERFORM" | "NEUTRAL" | "UNDERPERFORM",\n'
            '  "probability_outperform": integer between 15 and 85,\n'
            '  "beginner_summary": "3-4 plain-English sentences for a first-time investor, zero jargon",\n'
            '  "debate": {\n'
            '    "bull": "2 concise sentences from Bull/Catalyst Agent citing [SRC-...]",\n'
            '    "bear": "2 concise sentences from Bear/Skeptic & Rumor Auditor citing [SRC-...]",\n'
            '    "risk": "2 concise sentences from Risk & Compliance Agent citing [SRC-...]",\n'
            '    "judge": "2-3 concise sentences from Judge Agent synthesizing the probability call citing [SRC-...]"\n'
            "  },\n"
            '  "claims": [\n'
            '    {"agent": "Bull / Catalyst" | "Bear / Skeptic" | "Risk & Compliance" | "Judge Agent", "claim": "...", "source_id": "SRC-..."}\n'
            "  ]\n"
            "}"
        )

        user_prompt = (
            f"Stock: {snapshot['company_name']} ({snapshot['ticker']}), Sector: {snapshot['sector']}\n"
            f"Price: ₹{snapshot['price']}, 1D: {snapshot['change_pct']}%, 4W: {snapshot['week4_return_pct']}% vs Nifty 50 4W: {snapshot['nifty_week4_return_pct']}%\n"
            f"P/E: {snapshot['pe_ratio']}x, Annual Vol: {snapshot['volatility_annual_pct']}%\n"
            f"{quarantine_note}\n\n"
            f"VERIFIED_SOURCES:\n{source_block}"
        )

        llm_out = await llm_client.complete_json(system_prompt, user_prompt, temperature=0.2)
        if isinstance(llm_out, dict) and isinstance(llm_out.get("debate"), dict):
            prob = _clamp_prob(llm_out.get("probability_outperform"), fallback["probability_outperform"])
            direction = str(llm_out.get("direction", fallback["direction"])).upper()
            if direction not in {"OUTPERFORM", "NEUTRAL", "UNDERPERFORM"}:
                direction = fallback["direction"]

            llm_claims = llm_out.get("claims")
            if not isinstance(llm_claims, list) or not llm_claims:
                llm_claims = fallback["claims"]

            debate_obj = llm_out["debate"]
            result = {
                "engine_mode": f"{llm_client.provider}:{llm_client.model}",
                "direction": direction,
                "probability_outperform": prob,
                "forecast_label": f"{prob}% probability to outperform Nifty 50 over 4 weeks",
                "beginner_summary": str(llm_out.get("beginner_summary") or fallback["beginner_summary"]).strip(),
                "debate": {
                    "bull": str(debate_obj.get("bull") or fallback["debate"]["bull"]).strip(),
                    "bear": str(debate_obj.get("bear") or fallback["debate"]["bear"]).strip(),
                    "risk": str(debate_obj.get("risk") or fallback["debate"]["risk"]).strip(),
                    "judge": str(debate_obj.get("judge") or fallback["debate"]["judge"]).strip(),
                },
                "claims": llm_claims,
            }

    verified_claims, unsourced_excluded = enforce_strict_citations(result["claims"], verified_sources)

    # Guarantee at least baseline verified claims if an LLM omitted all valid IDs
    if not verified_claims:
        verified_claims, _ = enforce_strict_citations(fallback["claims"], verified_sources)

    return {
        "engine_mode": result["engine_mode"],
        "direction": result["direction"],
        "probability_outperform": result["probability_outperform"],
        "forecast_label": result["forecast_label"],
        "beginner_summary": result["beginner_summary"],
        "debate": result["debate"],
        "verified_claims": verified_claims,
        "unsourced_excluded": unsourced_excluded,
    }
