"""Token cost estimation.

Isolated in its own module so the pricing logic is easy to find, test, and
reason about. The result is always an *estimate* — real billing is owned by
Google (Vertex AI) — but a good estimate is what makes cost observable
per-request.
"""

from __future__ import annotations


def estimate_cost_usd(
    input_tokens: int,
    output_tokens: int,
    input_cost_per_1k: float,
    output_cost_per_1k: float,
) -> float:
    """Estimate the USD cost of a single model call.

    cost = (input_tokens / 1000) * input_rate
         + (output_tokens / 1000) * output_rate

    Rates are passed in (not hardcoded) so they can be configured via env vars
    as pricing changes. Rounded to 6 decimals because per-request costs are
    fractions of a cent.
    """
    input_cost = (input_tokens / 1000.0) * input_cost_per_1k
    output_cost = (output_tokens / 1000.0) * output_cost_per_1k
    return round(input_cost + output_cost, 6)
