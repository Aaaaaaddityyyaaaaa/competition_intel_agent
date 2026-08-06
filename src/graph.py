from __future__ import annotations

import logging

from langgraph.graph import StateGraph, END

from src.state import GraphState
from src.intake.nodes import propose_node, verify_node, dedupe_node, finalize_node
from src.ingestion.ingestion_nodes import run_scrapers_node
from src.grounding.nodes import extract_and_validate_node
from src.dedup_cluster.dedup_cluster_nodes import dedupe_claims_node, cluster_pain_points_node
from src.report.report_nodes import generate_report_node

logger = logging.getLogger(__name__)


def build_graph():
    graph = StateGraph(GraphState)

    
    graph.add_node("propose", propose_node)
    graph.add_node("verify", verify_node)
    graph.add_node("dedupe", dedupe_node)
    graph.add_node("finalize_intake", finalize_node)

    graph.set_entry_point("propose")
    graph.add_edge("propose", "verify")
    graph.add_edge("verify", "dedupe")
    graph.add_edge("dedupe", "finalize_intake")

    
    graph.add_node("run_scrapers", run_scrapers_node)
    graph.add_edge("finalize_intake", "run_scrapers")

    
    graph.add_node("extract_and_validate", extract_and_validate_node)
    graph.add_edge("run_scrapers", "extract_and_validate")

    
    graph.add_node("dedupe_claims", dedupe_claims_node)
    graph.add_node("cluster_pain_points", cluster_pain_points_node)
    graph.add_edge("extract_and_validate", "dedupe_claims")
    graph.add_edge("dedupe_claims", "cluster_pain_points")

    
    graph.add_node("generate_report", generate_report_node)
    graph.add_edge("cluster_pain_points", "generate_report")
    graph.add_edge("generate_report", END)

    return graph.compile()


def run_pipeline(
    target_name: str,
    target_description: str,
    competitor_names: list[str],
    news_data_path: str = "data/google_news.json",
    trustpilot_data_path: str = "data/trustpilot_reviews.json",
    output_dir: str = "output",
) -> GraphState:
    app = build_graph()
    initial_state = GraphState(
        target_company_name=target_name,
        target_company_description=target_description,
        competitor_names=competitor_names,
        news_data_path=news_data_path,
        trustpilot_data_path=trustpilot_data_path,
        output_dir=output_dir,
    )
    result = app.invoke(initial_state)
    
    return GraphState.model_validate(result)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    
    final_state = run_pipeline(
        target_name="AWS",
        target_description=(
            "A cloud infrastructure platform providing computing, storage, "
            "and networking services for businesses and developers."
        ),
        competitor_names=["GCP", "Azure", "DigitalOcean", "Linode"],
    )

    print("\n--- Target Company ---")
    print(final_state.target_company.model_dump_json(indent=2))
    print("\n--- Competitors ---")
    for c in final_state.competitors:
        print(c.model_dump_json(indent=2))
    if final_state.errors:
        print("\n--- Errors ---")
        for e in final_state.errors:
            print(f"- {e}")

    print(f"\n--- Claims ({len(final_state.claims)} accepted, {len(final_state.rejected_claims)} rejected) ---")
    for c in final_state.claims:
        print(f"[{c.company}][{c.dimension}][{c.sentiment}] {c.statement}")
        print(f"   quote: {c.quote[:100]}...")

    print(f"\n--- Deduped claims: {len(final_state.deduped_claims)} ---")
    print(f"--- Pain point clusters: {len(final_state.pain_point_clusters)} ---")
    for cluster in final_state.pain_point_clusters:
        print(f"[{'DOMAIN-WIDE' if cluster.is_domain_wide else 'company-specific'}] {cluster.label} - {cluster.companies}")

    print(f"\n--- Report written to: {final_state.report_path} ---")
    print(f"--- Evidence written to: {final_state.evidence_path} ---")
