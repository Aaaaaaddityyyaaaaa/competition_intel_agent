from __future__ import annotations

import logging

from src.state import GraphState
from src.intake.schema import TargetCompany, Competitor
from src.intake.llm_propose import propose_domains_and_descriptions
from src.intake.domain_resolver import domain_resolves, normalize_domain
from src.intake.dedupe import find_duplicates

logger = logging.getLogger(__name__)


def propose_node(state: GraphState) -> dict:
    
    result = propose_domains_and_descriptions(
        state.target_company_name,
        state.target_company_description,
        state.competitor_names,
    )

    if result is None:
        # LLM call failed entirely - build placeholder entries flagged
        # for manual review rather than crashing the pipeline.
        target = TargetCompany(
            name=state.target_company_name,
            description=state.target_company_description,
        )
        competitors = [
            Competitor(name=n, needs_manual_review=True, review_reason="LLM proposal failed")
            for n in state.competitor_names
        ]
        return {
            "target_company": target,
            "competitors": competitors,
            "errors": state.errors + ["LLM domain proposal failed - see logs"],
        }

    target = TargetCompany(
        name=state.target_company_name,
        description=state.target_company_description,
        domain=result.target.domain,
    )

    competitors = []
    for proposed in result.competitors:
        needs_review = proposed.domain is None
        competitors.append(
            Competitor(
                name=proposed.name,
                description=proposed.description,
                domain=proposed.domain,
                needs_manual_review=needs_review,
                review_reason="LLM could not confidently propose a domain" if needs_review else None,
            )
        )

    return {"target_company": target, "competitors": competitors}


def verify_node(state: GraphState) -> dict:
    """Plain-code DNS check on every proposed domain."""
    target = state.target_company
    if target and target.domain:
        target = target.model_copy(update={
            "domain_verified": domain_resolves(target.domain),
            "domain": normalize_domain(target.domain),
        })

    competitors = []
    for comp in state.competitors:
        if comp.domain:
            verified = domain_resolves(comp.domain)
            updates = {
                "domain": normalize_domain(comp.domain),
                "domain_verified": verified,
            }
            if not verified:
                updates["needs_manual_review"] = True
                updates["review_reason"] = f"Proposed domain '{comp.domain}' did not resolve via DNS"
            comp = comp.model_copy(update=updates)
        competitors.append(comp)

    return {"target_company": target, "competitors": competitors}


def dedupe_node(state: GraphState) -> dict:
    """Plain-code duplicate detection across competitors and vs target."""
    competitors = [c.model_copy() for c in state.competitors]
    target_domain = state.target_company.domain if state.target_company else None
    find_duplicates(state.target_company_name, target_domain, competitors)
    return {"competitors": competitors}


def finalize_node(state: GraphState) -> dict:
    """Summarize what needs manual attention before ingestion proceeds."""
    flagged = [c for c in state.competitors if c.needs_manual_review]
    if flagged:
        names = ", ".join(c.name for c in flagged)
        logger.warning(
            "%d competitor(s) need manual review before proceeding: %s",
            len(flagged), names,
        )
        for c in flagged:
            logger.warning("  - %s: %s", c.name, c.review_reason)
    else:
        logger.info("All competitors resolved and verified cleanly.")

    if state.target_company and not state.target_company.domain_verified:
        logger.warning(
            "Target company '%s' domain could not be verified - "
            "domain-dependent sources (e.g. Trustpilot) will be skipped for it.",
            state.target_company_name,
        )

    return {}
