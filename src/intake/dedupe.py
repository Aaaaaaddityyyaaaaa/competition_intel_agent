from __future__ import annotations

from .domain_resolver import normalize_domain


def normalize_name(name: str) -> str:
    return name.strip().lower()


def find_duplicates(
    target_name: str,
    target_domain: str | None,
    competitors: list, 
) -> None:
    """
    Mutates `competitors` in place, setting is_duplicate/duplicate_of on
    any competitor whose domain matches another entry (including the
    target company) or whose normalized name exactly matches another.
    """
    seen_domains: dict[str, str] = {}
    if target_domain:
        seen_domains[normalize_domain(target_domain)] = target_name

    seen_names: dict[str, str] = {normalize_name(target_name): target_name}

    for comp in competitors:
        norm_domain = normalize_domain(comp.domain) if comp.domain else None
        norm_name = normalize_name(comp.name)

        if norm_domain and norm_domain in seen_domains:
            comp.is_duplicate = True
            comp.duplicate_of = seen_domains[norm_domain]
            comp.needs_manual_review = True
            comp.review_reason = f"Domain '{norm_domain}' matches '{comp.duplicate_of}'"
            continue

        if norm_name in seen_names:
            comp.is_duplicate = True
            comp.duplicate_of = seen_names[norm_name]
            comp.needs_manual_review = True
            comp.review_reason = f"Name matches '{comp.duplicate_of}'"
            continue

        if norm_domain:
            seen_domains[norm_domain] = comp.name
        seen_names[norm_name] = comp.name
