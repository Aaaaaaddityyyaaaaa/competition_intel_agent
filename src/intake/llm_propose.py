from __future__ import annotations

import logging
import os
from typing import Optional

from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Update if Groq deprecates this model - check https://console.groq.com/docs/models
MODEL_NAME = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """You identify companies and propose their official website domain.

You will be given a target company (name + description) for context, and a \
list of competitor names. For the target company and EACH competitor, propose:
- domain: the company's actual official website domain (e.g. "asana.com"), \
no protocol, no path. Use the target company's description to disambiguate \
short or ambiguous names (e.g. if the target is a cloud infrastructure \
company, "AWS" means Amazon Web Services -> aws.amazon.com, NOT an unrelated \
small business that happens to share the acronym).
- description: a single sentence describing what that company does.

If you are not confident of the correct domain for a name (e.g. it's too \
ambiguous or you don't recognize it), set domain to null rather than \
guessing - a wrong guess is worse than no guess, since it will be checked \
against DNS afterward and a wrong domain would silently pull in data about \
the wrong company.
"""


class ProposedEntity(BaseModel):
    domain: Optional[str] = None
    description: str


class ProposedCompetitor(ProposedEntity):
    name: str


class ProposalResult(BaseModel):
    target: ProposedEntity
    competitors: list[ProposedCompetitor]


def _get_client() -> Optional[ChatGroq]:
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        logger.error(
            "GROQ_API_KEY not set - cannot propose domains. "
            "Get a free key at https://console.groq.com/keys"
        )
        return None
    return ChatGroq(model=MODEL_NAME, api_key=api_key, temperature=0)


def propose_domains_and_descriptions(
    target_name: str,
    target_description: str,
    competitor_names: list[str],
) -> Optional[ProposalResult]:
    """
    Single Groq call (via langchain-groq) proposing domains/descriptions
    for the target company and every competitor. Returns None (never
    raises) on any failure - caller should treat this as "no proposals
    available" and fall back to manual-review flags rather than crashing.
    """
    client = _get_client()
    if client is None:
        return None

    structured_client = client.with_structured_output(ProposalResult)

    user_prompt = (
        f"Target company: {target_name}\n"
        f"Description: {target_description}\n\n"
        f"Competitors to resolve: {competitor_names}"
    )

    try:
        result = structured_client.invoke([
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=user_prompt),
        ])
        return result
    except Exception as exc:
        logger.error("Groq structured-output call failed: %s", exc)
        return None
