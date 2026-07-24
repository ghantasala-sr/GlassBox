"""Request and response schemas for the /ask endpoint.

Kept separate from the app so the API contract is easy to read in isolation.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Scenario(str, Enum):
    """Demo scenarios that shape how a request behaves.

    These exist so the demo can show, side by side, what "healthy" and
    "unhealthy" traffic look like in SigNoz. The behavior of each is clearly
    labeled as a simulation in the request handler.
    """

    NORMAL = "normal"  # Call Gemini normally.
    SLOW = "slow"  # Add artificial latency (simulated slow dependency).
    FAIL = "fail"  # Raise a controlled error (simulated failure).


class AskRequest(BaseModel):
    """Input to POST /ask."""

    question: str = Field(..., min_length=1, description="The user's question.")
    session_id: str | None = Field(
        default=None,
        description="Optional client/session identifier for cost attribution.",
    )
    scenario: Scenario = Field(
        default=Scenario.NORMAL,
        description="Demo scenario controlling request behavior.",
    )


class AskResponse(BaseModel):
    """Output of POST /ask."""

    answer: str
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    latency_ms: float
