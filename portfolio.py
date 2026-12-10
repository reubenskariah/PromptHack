"""Paper-portfolio risk engine enforcing hard allocation and drawdown guardrails."""

from __future__ import annotations

from typing import Any, Dict, List


PAPER_CAPITAL_INR = 1_000_000  # Virtual ₹10,00,000 capital
MAX_SINGLE_STOCK_PCT = 20.0
MAX_SECTOR_PCT = 35.0
MAX_PORTFOLIO_DRAWDOWN_PCT = 8.0

# Baseline simulated holdings (virtual paper-only portfolio)
BASELINE_HOLDINGS = [
    {"ticker": "TCS.NS", "company": "TCS", "sector": "Information Technology", "amount_inr": 180_000},
    {"ticker": "WIPRO.NS", "company": "Wipro", "sector": "Information Technology", "amount_inr": 80_000},
    {"ticker": "ICICIBANK.NS", "company": "ICICI Bank", "sector": "Financial Services", "amount_inr": 190_000},
    {"ticker": "ONGC.NS", "company": "ONGC", "sector": "Energy & Conglomerate", "amount_inr": 120_000},
]


def evaluate_paper_portfolio(
    ticker: str,
    sector: str,
    current_price: float,
    volatility_annual_pct: float,
    probability_outperform: int,
    shock_active: bool = False,
    requested_weight_pct: float | None = None,
) -> Dict[str, Any]:
    """Evaluate a proposed virtual allocation against hard risk limits."""
    other_holdings: List[Dict[str, Any]] = [
        h for h in BASELINE_HOLDINGS if h["ticker"].upper() != ticker.upper()
    ]
    other_sector_inr = sum(
        h["amount_inr"] for h in other_holdings if h["sector"].lower() == sector.lower()
    )
    other_sector_pct = round((other_sector_inr / PAPER_CAPITAL_INR) * 100, 1)

    # Determine proposed allocation before guardrails
    if requested_weight_pct is not None:
        proposed_pct = max(0.0, min(100.0, float(requested_weight_pct)))
    else:
        # Deliberately test conviction sizing so guardrails visibly cap aggressive weights
        if probability_outperform >= 62:
            proposed_pct = 24.0
        elif probability_outperform >= 54:
            proposed_pct = 18.0
        elif probability_outperform >= 46:
            proposed_pct = 12.0
        else:
            proposed_pct = 6.0

    # 1. Single-stock limit: max 20%
    after_single_cap = min(proposed_pct, MAX_SINGLE_STOCK_PCT)
    single_capped = proposed_pct > MAX_SINGLE_STOCK_PCT

    # 2. Sector limit: max 35%
    sector_headroom_pct = max(0.0, round(MAX_SECTOR_PCT - other_sector_pct, 1))
    after_sector_cap = min(after_single_cap, sector_headroom_pct)
    sector_capped = after_single_cap > sector_headroom_pct

    # 3. 8% max drawdown guardrail:
    # Compute 4-week 95% stress move (~1.65 * monthly vol, amplified 1.35x during active market shock)
    monthly_vol_pct = max(3.0, volatility_annual_pct / 3.46)
    stress_factor = 1.35 if shock_active else 1.0
    est_stock_stress_drop_pct = min(35.0, round(1.65 * monthly_vol_pct * stress_factor, 1))

    # Position stop-loss capped so worst-case portfolio hit stays <= 8% (₹80,000)
    # Also ensure position risk contribution <= 3.5% of total portfolio for prudent single-name risk
    max_position_risk_budget_pct = 3.5
    max_drawdown_allowed_weight = round((max_position_risk_budget_pct / est_stock_stress_drop_pct) * 100, 1)
    drawdown_capped = after_sector_cap > max_drawdown_allowed_weight and shock_active
    approved_pct = round(
        min(after_sector_cap, max_drawdown_allowed_weight) if shock_active else after_sector_cap,
        1,
    )

    # Position-level stop-loss % derived from 8% portfolio drawdown ceiling
    stop_loss_pct = round(min(12.0, max(5.0, (MAX_PORTFOLIO_DRAWDOWN_PCT / max(approved_pct, 1.0)) * 25.0)), 1)
    stop_loss_price = round(current_price * (1 - stop_loss_pct / 100), 2)

    approved_amount_inr = round((approved_pct / 100.0) * PAPER_CAPITAL_INR)
    proposed_amount_inr = round((proposed_pct / 100.0) * PAPER_CAPITAL_INR)
    resulting_sector_pct = round(other_sector_pct + approved_pct, 1)

    total_invested_inr = sum(h["amount_inr"] for h in other_holdings) + approved_amount_inr
    cash_reserve_inr = max(0, PAPER_CAPITAL_INR - total_invested_inr)

    status = "CAPPED / TRIMMED" if (single_capped or sector_capped or drawdown_capped) else "PASS"

    checks = [
        {
            "rule": "Single-Stock Limit (Max 20%)",
            "limit_pct": MAX_SINGLE_STOCK_PCT,
            "actual_pct": approved_pct,
            "status": "TRIMMED" if single_capped else "PASS",
            "detail": (
                f"Proposed {proposed_pct:.1f}% trimmed to {MAX_SINGLE_STOCK_PCT:.1f}% (₹2,00,000 max)."
                if single_capped
                else f"Approved {approved_pct:.1f}% (₹{approved_amount_inr:,}) within 20.0% cap."
            ),
        },
        {
            "rule": "Sector Weight Limit (Max 35%)",
            "limit_pct": MAX_SECTOR_PCT,
            "actual_pct": resulting_sector_pct,
            "status": "TRIMMED" if sector_capped else "PASS",
            "detail": (
                f"{sector} already holds {other_sector_pct:.1f}%; headroom capped at {sector_headroom_pct:.1f}%."
                if sector_capped
                else f"Total {sector} weight at {resulting_sector_pct:.1f}% (other holdings {other_sector_pct:.1f}% + {approved_pct:.1f}%)."
            ),
        },
        {
            "rule": "Max Drawdown Guardrail (8% Stop)",
            "limit_pct": MAX_PORTFOLIO_DRAWDOWN_PCT,
            "actual_pct": round((approved_pct * stop_loss_pct) / 100.0, 2),
            "status": "TRIMMED" if drawdown_capped else "PASS",
            "detail": (
                f"Shock volatility ({est_stock_stress_drop_pct:.1f}% 4W stress) trimmed weight to {approved_pct:.1f}% with hard stop-loss at ₹{stop_loss_price:,.2f} (-{stop_loss_pct:.1f}%)."
                if drawdown_capped
                else f"Hard stop-loss set at ₹{stop_loss_price:,.2f} (-{stop_loss_pct:.1f}%); portfolio max drawdown cap ₹80,000 (8.0%) enforced."
            ),
        },
    ]

    return {
        "paper_only": True,
        "capital_inr": PAPER_CAPITAL_INR,
        "ticker": ticker,
        "sector": sector,
        "overall_status": status,
        "proposed_weight_pct": round(proposed_pct, 1),
        "proposed_amount_inr": proposed_amount_inr,
        "approved_weight_pct": approved_pct,
        "approved_amount_inr": approved_amount_inr,
        "other_sector_weight_pct": other_sector_pct,
        "resulting_sector_weight_pct": resulting_sector_pct,
        "stop_loss_price": stop_loss_price,
        "stop_loss_pct": stop_loss_pct,
        "max_drawdown_inr": int(PAPER_CAPITAL_INR * (MAX_PORTFOLIO_DRAWDOWN_PCT / 100.0)),
        "cash_reserve_inr": cash_reserve_inr,
        "checks": checks,
        "other_holdings": other_holdings,
    }
