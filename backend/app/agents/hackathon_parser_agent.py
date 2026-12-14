"""Agno Agent for extracting structured Hackathon metadata from pasted event URLs or text."""

from __future__ import annotations

import logging
import re
from datetime import date

import httpx

from app.agents.base import RunnerOverride, run_agent_with_fallback
from app.schemas.hackathon import HackathonExtractProposal

logger = logging.getLogger("student_os.agents.hackathon")


def _try_fetch_url_snippet(raw_input: str) -> str:
    candidate = raw_input.strip()
    if not re.match(r"^https?://\S+$", candidate, flags=re.IGNORECASE):
        return ""
    try:
        with httpx.Client(timeout=6.0, follow_redirects=True) as client:
            resp = client.get(candidate, headers={"User-Agent": "StudentOS-HackathonRadar/1.0"})
            if resp.status_code != 200:
                return ""
            html = resp.text[:30000]
            # Strip script/style blocks and collapse tags into plain text snippet
            html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.DOTALL | re.IGNORECASE)
            text = re.sub(r"<[^>]+>", " ", html)
            text = re.sub(r"\s+", " ", text).strip()
            return text[:4500]
    except Exception as exc:
        logger.debug("Optional URL metadata fetch skipped/failed: %s", exc)
        return ""


def parse_hackathon_url_or_text(
    *,
    url_or_text: str,
    fetch_url_metadata: bool = True,
    reference_date: date | None = None,
    runner_override: RunnerOverride | None = None,
) -> tuple[HackathonExtractProposal, str]:
    ref_d = reference_date or date.today()
    fetched_snippet = _try_fetch_url_snippet(url_or_text) if fetch_url_metadata else ""

    prompt_parts = [
        f"Reference Date (today): {ref_d.isoformat()}",
        "\n--- HACKATHON URL OR ANNOUNCEMENT TEXT ---",
        url_or_text.strip()[:6000],
    ]
    if fetched_snippet:
        prompt_parts.append(f"\n--- FETCHED PAGE TEXT SNIPPET ---\n{fetched_snippet}")

    prompt_parts.append(
        "\nExtract structured HackathonExtractProposal with ISO start_date and end_date (YYYY-MM-DD), "
        "mode ('online'|'offline'|'hybrid'), themes list, city/coordinates if offline/hybrid, and registration_deadline if stated."
    )

    proposal, model_used = run_agent_with_fallback(
        name="HackathonParserAgent",
        description="Extracts structured hackathon details from event URLs and announcement text.",
        instructions=[
            "You parse college and global hackathon announcements into HackathonExtractProposal.",
            "Always emit valid ISO dates YYYY-MM-DD for start_date and end_date (with end_date >= start_date).",
            "Identify source_platform ('devfolio', 'unstop', 'mlh', 'devpost', 'kaggle', or 'other').",
            "Extract concise domain themes (e.g. 'AI/ML', 'Systems', 'FinTech', 'Web3', 'Healthcare', 'Hardware').",
        ],
        prompt="\n".join(prompt_parts),
        output_schema=HackathonExtractProposal,
        runner_override=runner_override,
    )
    return proposal, model_used
