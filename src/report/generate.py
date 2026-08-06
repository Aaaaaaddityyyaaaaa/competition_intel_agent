from __future__ import annotations

import json
import logging
from pathlib import Path

from src.state import GraphState

logger = logging.getLogger(__name__)


def _company_overview_section(state: GraphState) -> str:
    lines = [
        "## Company Overview",
        "",
        f"**{state.target_company_name}**",
        "",
        state.target_company_description,
        "",
    ]
    if state.target_company and state.target_company.domain:
        verified = "✓ verified" if state.target_company.domain_verified else "⚠ unverified"
        lines.append(f"Domain: {state.target_company.domain} ({verified})")
        lines.append("")
    return "\n".join(lines)


def _competitor_landscape_section(state: GraphState) -> str:
    lines = ["## Competitor Landscape", ""]
    active = [c for c in state.competitors if not c.is_duplicate]
    skipped = [c for c in state.competitors if c.is_duplicate]

    for comp in active:
        verified = "✓" if comp.domain_verified else "⚠ unverified"
        lines.append(f"- **{comp.name}** ({comp.domain or 'domain unknown'}, {verified}) - {comp.description or 'no description available'}")
    lines.append("")

    if skipped:
        lines.append("_Skipped as duplicates:_")
        for comp in skipped:
            lines.append(f"- {comp.name} (duplicate of {comp.duplicate_of})")
        lines.append("")

    return "\n".join(lines)


def _comparison_section(state: GraphState) -> str:
    lines = ["## Feature & Positioning Comparison", ""]

    by_company: dict[str, list] = {}
    for claim in state.deduped_claims:
        by_company.setdefault(claim.company, []).append(claim)

    for company, claims in by_company.items():
        lines.append(f"### {company}")
        lines.append("")
        for dim in ("feature", "pricing", "ux", "support", "positioning"):
            dim_claims = [c for c in claims if c.dimension == dim]
            if not dim_claims:
                continue
            lines.append(f"**{dim.capitalize()}:**")
            for c in dim_claims:
                source_note = f"(from {c.merged_count} source{'s' if c.merged_count > 1 else ''})" if c.merged_count > 1 else ""
                lines.append(f"- [{c.sentiment}] {c.statement} {source_note}")
            lines.append("")

    return "\n".join(lines)


def _pain_points_section(state: GraphState) -> str:
    lines = ["## Domain-Wide Pain Points & Opportunities", ""]

    domain_wide = [c for c in state.pain_point_clusters if c.is_domain_wide]
    company_specific = [c for c in state.pain_point_clusters if not c.is_domain_wide]

    if domain_wide:
        lines.append("### Domain-wide (affects most/all companies analyzed)")
        lines.append("")
        for cluster in domain_wide:
            lines.append(f"**{cluster.label}** — affects: {', '.join(cluster.companies)}")
            for idx in cluster.claim_indices:
                if idx < len(state.deduped_claims):
                    lines.append(f"  - {state.deduped_claims[idx].statement}")
            lines.append("")
        lines.append(
            f"_These are unsolved problems across the competitive set - "
            f"potential opportunities for {state.target_company_name} to differentiate._"
        )
        lines.append("")

    if company_specific:
        lines.append("### Company-specific weaknesses")
        lines.append("")
        for cluster in company_specific:
            lines.append(f"**{cluster.label}** — affects: {', '.join(cluster.companies)}")
            for idx in cluster.claim_indices:
                if idx < len(state.deduped_claims):
                    lines.append(f"  - {state.deduped_claims[idx].statement}")
            lines.append("")

    if not state.pain_point_clusters:
        lines.append("_No pain-point clusters were generated - see rejected_claims / errors for why._")
        lines.append("")

    return "\n".join(lines)


def _opportunities_section(state: GraphState) -> str:
    lines = ["## Opportunities & Gaps", ""]

    target_claims = [c for c in state.deduped_claims if c.company == state.target_company_name]
    target_dims = {c.dimension for c in target_claims}

    competitor_claims = [c for c in state.deduped_claims if c.company != state.target_company_name]
    competitor_dims = {c.dimension for c in competitor_claims}

    gaps = competitor_dims - target_dims
    if gaps:
        lines.append(f"Dimensions where competitors have documented claims but {state.target_company_name} does not (worth investigating):")
        for dim in sorted(gaps):
            lines.append(f"- {dim}")
        lines.append("")
    else:
        lines.append("No clear dimension-level gaps detected from available evidence.")
        lines.append("")

    return "\n".join(lines)


def generate_brief_markdown(state: GraphState) -> str:
    sections = [
        f"# Competitive Intelligence Brief: {state.target_company_name}",
        "",
        _company_overview_section(state),
        _competitor_landscape_section(state),
        _comparison_section(state),
        _pain_points_section(state),
        _opportunities_section(state),
    ]
    return "\n".join(sections)


def generate_evidence_json(state: GraphState) -> dict:
    
    claims_out = []
    for claim in state.deduped_claims:
        claims_out.append({
            "company": claim.company,
            "dimension": claim.dimension,
            "sentiment": claim.sentiment,
            "statement": claim.statement,
            "sources": claim.sources,
            "merged_source_count": claim.merged_count,
        })

    pain_points_out = []
    for cluster in state.pain_point_clusters:
        pain_points_out.append({
            "label": cluster.label,
            "companies": cluster.companies,
            "is_domain_wide": cluster.is_domain_wide,
            "claims": [
                state.deduped_claims[i].statement
                for i in cluster.claim_indices
                if i < len(state.deduped_claims)
            ],
        })

    rejected_out = [
        {"company": r.claim.company, "statement": r.claim.statement, "reason": r.reason}
        for r in state.rejected_claims
    ]

    return {
        "target_company": state.target_company_name,
        "competitors": [c.name for c in state.competitors if not c.is_duplicate],
        "claims": claims_out,
        "pain_point_clusters": pain_points_out,
        "rejected_claims": rejected_out,
        "errors": state.errors,
    }


def write_report_files(state: GraphState, output_dir: str = "output") -> tuple[str, str]:
    """Writes both deliverable files to `output_dir`, returns their paths."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    brief_path = out_path / "competitive_brief.md"
    evidence_path = out_path / "evidence.json"

    brief_path.write_text(generate_brief_markdown(state), encoding="utf-8")
    evidence_path.write_text(json.dumps(generate_evidence_json(state), indent=2), encoding="utf-8")

    logger.info("Wrote report files: %s, %s", brief_path, evidence_path)
    return str(brief_path), str(evidence_path)
