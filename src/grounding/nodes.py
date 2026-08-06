from __future__ import annotations

import logging
from collections import defaultdict

from src.state import GraphState
from .loader import load_all_docs
from .extract import extract_claims_for_companies
from .validator import validate_claims

logger = logging.getLogger(__name__)


def extract_and_validate_node(state: GraphState) -> dict:
    companies_to_process = []
    if state.target_company:
        companies_to_process.append((state.target_company.name, state.target_company.domain))
    for comp in state.competitors:
        if comp.is_duplicate:
            continue  
        companies_to_process.append((comp.name, comp.domain))

    
    companies_docs: dict[str, list] = {}
    docs_by_id_by_company: dict[str, dict] = {}

    for company_name, domain in companies_to_process:
        docs = load_all_docs(
            news_path=state.news_data_path,
            trustpilot_path=state.trustpilot_data_path,
            company_key=company_name,
            company_domain=domain,
        )
        if not docs:
            logger.warning("No source docs available for '%s' - skipping extraction", company_name)
        companies_docs[company_name] = docs
        docs_by_id_by_company[company_name] = {d.id: d for d in docs}

    
    all_extracted = extract_claims_for_companies(companies_docs)

    
    extracted_by_company = defaultdict(list)
    for ec in all_extracted:
        extracted_by_company[ec.company].append(ec)

    all_claims = []
    all_rejected = []

    for company_name, _ in companies_to_process:
        extracted = extracted_by_company.get(company_name, [])
        docs_by_id = docs_by_id_by_company.get(company_name, {})

        accepted, rejected = validate_claims(company_name, extracted, docs_by_id)
        all_claims.extend(accepted)
        all_rejected.extend(rejected)

        logger.info(
            "%s: %d claims extracted, %d grounded and accepted, %d rejected",
            company_name, len(extracted), len(accepted), len(rejected),
        )

    return {"claims": all_claims, "rejected_claims": all_rejected}