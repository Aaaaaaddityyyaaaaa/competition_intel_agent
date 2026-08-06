import json
 
import requests
import streamlit as st
 
API_URL = "http://localhost:8000"
 
st.set_page_config(page_title="Competitive Intelligence Agent", layout="wide")
st.title("Competitive Intelligence & Market Gap Agent")
 
st.markdown(
    "Enter your company and 3-4 competitors. The agent pulls evidence from "
    "news and reviews, extracts grounded claims, and surfaces domain-wide "
    "pain points and opportunities."
)
 
if "analysis_result" not in st.session_state:
    st.session_state.analysis_result = None
    st.session_state.brief_content = None
    st.session_state.evidence_content = None
 
with st.form("intake_form"):
    st.subheader("Your Company")
    target_name = st.text_input("Company name", max_chars=150, placeholder="e.g. AWS")
    target_description = st.text_area(
        "Description (one paragraph - product, domain, target user)",
        max_chars=1000,
        placeholder="What does this company do, and who is it for?",
    )
 
    st.subheader("Competitors (3-4 required)")
    competitor_inputs = []
    cols = st.columns(4)
    for i, col in enumerate(cols):
        with col:
            competitor_inputs.append(
                st.text_input(f"Competitor {i + 1}" + ("" if i < 3 else " (optional)"), max_chars=150, key=f"comp_{i}")
            )
 
    submitted = st.form_submit_button("Run Analysis")
 
if submitted:
    competitor_names = [c.strip() for c in competitor_inputs if c.strip()]
 
    if not target_name.strip():
        st.error("Company name is required.")
    elif not target_description.strip():
        st.error("Company description is required.")
    elif len(competitor_names) < 3:
        st.error("At least 3 competitors are required.")
    elif len(set(c.lower() for c in competitor_names)) != len(competitor_names):
        st.error("Competitor names must be distinct.")
    else:
        with st.spinner("Running analysis - this can take a minute or two..."):
            try:
                resp = requests.post(
                    f"{API_URL}/analyze",
                    json={
                        "target_name": target_name.strip(),
                        "target_description": target_description.strip(),
                        "competitor_names": competitor_names,
                    },
                    # 900s (15 min), not 300s: a full run does live
                    # scraping (SeleniumBase alone runs ~25-40s per
                    # company for Trustpilot) plus several sequential
                    # Groq calls that can each retry with 30-50s
                    # backoff on rate limits - a 5-6 company run can
                    # genuinely take longer than 5 minutes.
                    timeout=900,
                )
                resp.raise_for_status()
                st.session_state.analysis_result = resp.json()
            except requests.exceptions.ConnectionError:
                st.error(f"Could not reach the API at {API_URL}. Is `uvicorn api.main:app` running?")
                st.session_state.analysis_result = None
                st.stop()
            except requests.exceptions.Timeout:
                # ReadTimeout/ConnectTimeout aren't subclasses of
                # ConnectionError or HTTPError, so they weren't caught
                # by either clause above and were reaching Streamlit's
                # default handler, which dumps the full traceback into
                # the page - not something an end user should ever see.
                st.error(
                    "The analysis is taking longer than expected and timed out on "
                    "this end. It may still be running on the backend - check the "
                    "terminal running `uvicorn` to see if it finished. If it did, "
                    "the report files are already saved in `output/`. If it's "
                    "still stuck, the pipeline may be hitting a slow step (live "
                    "scraping or an LLM rate-limit retry) - try again, or increase "
                    "the timeout in this file if it happens consistently."
                )
                st.session_state.analysis_result = None
                st.stop()
            except requests.exceptions.HTTPError as exc:
                st.error(f"Analysis failed: {exc.response.text}")
                st.session_state.analysis_result = None
                st.stop()
            except requests.exceptions.RequestException as exc:
                # Catch-all for anything else requests can raise, so no
                # raw traceback ever reaches the UI - always show a
                # plain-language message instead.
                st.error(f"Analysis request failed unexpectedly: {exc}")
                st.session_state.analysis_result = None
                st.stop()
 
        # Fetch report file contents once, right after a successful run,
        # and cache them - so download buttons and inline display below
        # don't need a fresh request on every later rerun.
        st.session_state.brief_content = None
        st.session_state.evidence_content = None
        try:
            brief_resp = requests.get(f"{API_URL}/report/competitive_brief.md", timeout=10)
            if brief_resp.ok:
                st.session_state.brief_content = brief_resp.content
        except requests.exceptions.RequestException:
            pass
        try:
            evidence_resp = requests.get(f"{API_URL}/report/evidence.json", timeout=10)
            if evidence_resp.ok:
                st.session_state.evidence_content = evidence_resp.content
        except requests.exceptions.RequestException:
            pass
 
# Render results from session_state - survives reruns triggered by
# download buttons, tab switches, etc., not just the initial submit.
result = st.session_state.analysis_result
 
if result:
    st.success("Analysis complete.")
 
    tab_overview, tab_brief, tab_evidence = st.tabs(["Overview", "Full Report", "Evidence JSON"])
 
    with tab_overview:
        # --- Target company ---
        st.subheader(f"{result['target_company_name']}")
        domain_status = "✓ verified" if result["target_domain_verified"] else "⚠ unverified"
        st.caption(f"Domain: {result.get('target_domain', 'unknown')} ({domain_status})")
 
        # --- Competitors ---
        st.subheader("Competitors")
        for comp in result["competitors"]:
            if comp["is_duplicate"]:
                st.write(f"~~{comp['name']}~~ (skipped - duplicate)")
                continue
            status = "✓" if comp["domain_verified"] else "⚠ unverified"
            flag = " 🚩 needs review: " + comp["review_reason"] if comp["needs_manual_review"] else ""
            st.write(f"**{comp['name']}** ({comp.get('domain', 'unknown')}, {status}){flag}")
            if comp.get("description"):
                st.caption(comp["description"])
 
        # --- Claims ---
        st.subheader(f"Claims ({len(result['claims'])} grounded, {result['rejected_claim_count']} rejected as ungrounded)")
        by_company = {}
        for claim in result["claims"]:
            by_company.setdefault(claim["company"], []).append(claim)
 
        for company, claims in by_company.items():
            with st.expander(f"{company} ({len(claims)} claims)"):
                for c in claims:
                    sources_note = f" _(from {c['merged_source_count']} sources)_" if c["merged_source_count"] > 1 else ""
                    st.write(f"**[{c['dimension']}]** [{c['sentiment']}] {c['statement']}{sources_note}")
 
        # --- Pain points ---
        st.subheader("Pain Point Clusters")
        domain_wide = [p for p in result["pain_point_clusters"] if p["is_domain_wide"]]
        company_specific = [p for p in result["pain_point_clusters"] if not p["is_domain_wide"]]
 
        if domain_wide:
            st.markdown("**Domain-wide (opportunity for you to differentiate):**")
            for p in domain_wide:
                st.write(f"- {p['label']} — affects: {', '.join(p['companies'])}")
 
        if company_specific:
            st.markdown("**Company-specific weaknesses:**")
            for p in company_specific:
                st.write(f"- {p['label']} — affects: {', '.join(p['companies'])}")
 
        if not result["pain_point_clusters"]:
            st.info("No pain-point clusters generated (insufficient negative/mixed claims in the data).")
 
        # --- Errors ---
        if result["errors"]:
            with st.expander("⚠ Errors during this run"):
                for e in result["errors"]:
                    st.write(f"- {e}")
 
    with tab_brief:
        if st.session_state.brief_content:
            st.markdown(st.session_state.brief_content.decode("utf-8"))
            st.download_button(
                "Download competitive_brief.md",
                data=st.session_state.brief_content,
                file_name="competitive_brief.md",
                mime="text/markdown",
                key="download_brief",
            )
        else:
            st.info("Report file not available.")
 
    with tab_evidence:
        if st.session_state.evidence_content:
            try:
                evidence_data = json.loads(st.session_state.evidence_content)
                st.json(evidence_data)
            except json.JSONDecodeError:
                st.code(st.session_state.evidence_content.decode("utf-8"))
            st.download_button(
                "Download evidence.json",
                data=st.session_state.evidence_content,
                file_name="evidence.json",
                mime="application/json",
                key="download_evidence",
            )
        else:
            st.info("Evidence file not available.")
 