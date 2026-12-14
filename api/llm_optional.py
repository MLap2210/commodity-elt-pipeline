"""Optional (OP) LLM Market Commentary integration (Member 5 ownership).

Runs ONLY when `LLM_API_KEY` is configured in `.env`. Core pipeline works 100% without it.
"""

from __future__ import annotations

import os

from api.schemas import AnalysisResponse, CanonicalSymbol, FeedType, LLMAnalysisResponse


def generate_llm_commentary(
    symbol: CanonicalSymbol,
    feed: FeedType = "spot",
    analysis: AnalysisResponse | None = None,
) -> LLMAnalysisResponse:
    """Return optional AI commentary or a clean disabled status if LLM_API_KEY is empty.

    TODO [Member 5 - Optional]:
    Once core pipeline & dashboard are live, call a free-tier LLM endpoint (e.g. Groq)
    with quantitative numbers from `analysis` and return concise summary text.
    """
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        return LLMAnalysisResponse(
            enabled=False,
            symbol=symbol,
            commentary="Optional LLM module is disabled (set LLM_API_KEY to enable).",
            model=None,
        )
    raise NotImplementedError("TODO [Member 5 - Optional]: Wire optional LLM commentary provider")
