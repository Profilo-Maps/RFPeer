"""
RFPeer — Report Generator
Reads existing score_result.json files from output/ and regenerates REPORT.md + index.csv
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
INTAKE_DIR = BASE_DIR / "intake"
OUTPUT_DIR = BASE_DIR / "output"
MIN_SCORE = int(os.environ.get("MIN_SCORE", "6"))
GENERATED_AT = datetime.now(timezone.utc).isoformat()

MARKET_INTEL_SOURCES = {"nsf", "usaspending"}


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def collect_results():
    """Collect all scored relevant opportunities from output/."""
    results = []
    for src_dir in OUTPUT_DIR.iterdir():
        if not src_dir.is_dir() or src_dir.name in ("__pycache__",):
            continue
        source_id = src_dir.name
        for opp_dir in src_dir.iterdir():
            if not opp_dir.is_dir():
                continue
            opportunity_id = opp_dir.name
            score_result = load_json(opp_dir / "score_result.json")
            raw_data = load_json(opp_dir / "raw_data.json")
            if not score_result or not raw_data:
                continue

            # Also read urgency/days from intake status.json
            intake_status = load_json(
                INTAKE_DIR / source_id / opportunity_id / "status.json"
            ) or {}

            r = {
                "source_id": source_id,
                "opportunity_id": opportunity_id,
                "title": raw_data.get("title", opportunity_id),
                "score": score_result.get("score", 0),
                "reason": score_result.get("reason", ""),
                "key_match": score_result.get("key_match", []),
                "opportunity_type": score_result.get("opportunity_type", "Unknown"),
                "summary": score_result.get("summary", ""),
                "urgency": intake_status.get("urgency", "UNKNOWN"),
                "days_until_close": intake_status.get("days_until_close"),
                "close_date": raw_data.get("close_date", "") or intake_status.get("close_date", ""),
                "is_market_intel": source_id in MARKET_INTEL_SOURCES,
            }
            results.append(r)
    return results


def collect_all_scored_stats():
    """Count total scored/expired from intake status files."""
    total_scored = 0
    total_expired = 0
    for src_dir in INTAKE_DIR.iterdir():
        if not src_dir.is_dir() or src_dir.name == "manifest.json":
            continue
        for opp_dir in src_dir.iterdir():
            if not opp_dir.is_dir():
                continue
            st = load_json(opp_dir / "status.json")
            if st and st.get("scored") is True:
                total_scored += 1
            elif st and st.get("urgency") == "EXPIRED":
                total_expired += 1
    return total_scored, total_expired


def generate():
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Collecting scored results...")
    results = collect_results()
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Found {len(results)} relevant opportunities")

    total_scored, total_expired = collect_all_scored_stats()
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Total scored: {total_scored}, expired: {total_expired}")

    # ── Categorize ─────────────────────────────────────────────────────────────
    def sort_days(r):
        d = r.get("days_until_close")
        return d if d is not None else 9999

    urgency_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "UNKNOWN": 3, "EXPIRED": 4}

    urgent = sorted(
        [r for r in results if r.get("urgency") == "HIGH" and not r["is_market_intel"]],
        key=sort_days
    )

    solicitation_sources = {"toronto", "ontario", "la_data", "nyc_data", "canada_open", "bc_province"}
    solicitation_types = {"rfp", "rfq", "tender", "reoi", "rfq-bench", "opportunity",
                          "rfi", "solicitation", "notice", "ifb", "eoi", "request", "rft"}

    def is_solicitation(r):
        t = r.get("opportunity_type", "").lower()
        src = r.get("source_id", "")
        return (any(s in t for s in solicitation_types) or src in solicitation_sources) and not r["is_market_intel"]

    def is_open_grant(r):
        """Open grant programs (not awarded — so NOT NSF/usaspending market intel)."""
        src = r.get("source_id", "")
        t = r.get("opportunity_type", "").lower()
        grant_types = {"grant", "cooperative agreement", "sbir", "sttr"}
        return (any(g in t for g in grant_types) or src == "grants_gov") and not r["is_market_intel"]

    non_urgent = [r for r in results if r.get("urgency") != "HIGH"]

    solicitations = sorted(
        [r for r in non_urgent if is_solicitation(r)],
        key=lambda r: (urgency_order.get(r.get("urgency", "UNKNOWN"), 3), sort_days(r))
    )

    # Add urgent solicitations to top
    urgent_solicitations = [r for r in urgent if is_solicitation(r)]

    open_grants = sorted(
        [r for r in results if is_open_grant(r)],
        key=lambda r: (-r.get("score", 0), sort_days(r))
    )

    market_intel = sorted(
        [r for r in results if r["is_market_intel"]],
        key=lambda r: -r.get("score", 0)
    )

    # ── Write index.csv ────────────────────────────────────────────────────────
    index_path = OUTPUT_DIR / "index.csv"
    with open(index_path, "w", encoding="utf-8") as f:
        f.write("source_id,opportunity_id,title,score,urgency,close_date,days_until_close,opportunity_type\n")
        for r in sorted(results, key=lambda r: -r.get("score", 0)):
            title = r.get("title", "")[:80].replace(",", ";")
            f.write(
                f"{r['source_id']},{r['opportunity_id']},{title},"
                f"{r['score']},{r['urgency']},"
                f"{r.get('close_date','')},{r.get('days_until_close','')},{r.get('opportunity_type','')}\n"
            )
    print(f"[{datetime.now().strftime('%H:%M:%S')}] index.csv written ({len(results)} rows)")

    # ── Compute summary stats ──────────────────────────────────────────────────
    active_results = [r for r in results if not r["is_market_intel"]]
    urgent_cnt = len(urgent)
    medium_cnt = len([r for r in active_results if r.get("days_until_close") is not None and 8 <= r.get("days_until_close", 0) <= 30])
    long_cnt = len([r for r in active_results if r.get("days_until_close") is not None and r.get("days_until_close", 0) > 30])
    unknown_deadline_cnt = len([r for r in results if r.get("days_until_close") is None])

    top_opp = max(results, key=lambda r: r.get("score", 0)) if results else None

    # ── Write REPORT.md ────────────────────────────────────────────────────────
    report_path = OUTPUT_DIR / "REPORT.md"

    def deadline_str(r):
        cd = (r.get("close_date", "") or "")[:10] or "—"
        days = r.get("days_until_close")
        return cd, (str(days) if days is not None else "—")

    with open(report_path, "w", encoding="utf-8") as f:
        f.write(f"""# RFPeer -- Multi-Jurisdiction Opportunity Report

**Report Generated:** {GENERATED_AT}
**Opportunities Evaluated:** {total_scored + total_expired}
**Active Opportunities Scored:** {total_scored}
**Relevant Opportunities (>=6):** {len(results)}
**Threshold:** Score >= {MIN_SCORE}

> **Data Note:** The current intake is composed primarily of:
> - Municipal procurement portals (Toronto, NYC, LA) -- dominated by construction & facilities contracts
> - Open government data catalogs (BC Province, Ontario, Canada Open) -- published datasets, not solicitations
> - NSF research award records (market intelligence on funded projects)
> - US Federal grants.gov synopsis listings (title-only data)
>
> Active tech/data solicitations are rare in this dataset. Run Phase 1 with SAM.gov API key for broader US federal IT procurement coverage.

---

""")

        # Section 1: URGENT
        f.write("## URGENT -- Deadlines Within 7 Days\n\n")
        if urgent:
            f.write("| Source | Title | Score | Days | Deadline | Type |\n")
            f.write("|--------|-------|-------|------|----------|------|\n")
            for r in urgent:
                title = r.get("title", "")[:55]
                cd, days = deadline_str(r)
                otype = r.get("opportunity_type", "—")[:20]
                f.write(f"| {r['source_id']} | {title} | {r['score']} | {days} | {cd} | {otype} |\n")
            f.write("\n**Action:** Contact agencies immediately to clarify submission requirements.\n\n")
        else:
            f.write("*No high-urgency relevant opportunities at this time.*\n\n")

        # Section 2: Active Solicitations
        f.write("## Active Solicitations (RFP/RFQ/Tender)\n\n")
        all_solicitations = sorted(
            urgent_solicitations + solicitations,
            key=lambda r: (urgency_order.get(r.get("urgency", "UNKNOWN"), 3), sort_days(r))
        )
        if all_solicitations:
            f.write("| Source | Title | Score | Urgency | Deadline | Days | Type |\n")
            f.write("|--------|-------|-------|---------|----------|------|------|\n")
            for r in all_solicitations:
                title = r.get("title", "")[:55]
                cd, days = deadline_str(r)
                otype = r.get("opportunity_type", "—")[:20]
                urgency = r.get("urgency", "—")
                f.write(f"| {r['source_id']} | {title} | {r['score']} | {urgency} | {cd} | {days} | {otype} |\n")
            f.write(f"\n**Summary:** {len(all_solicitations)} active procurement opportunities matching our capabilities.\n\n")
        else:
            f.write("*No active solicitations above the threshold at this time.*\n\n")
            f.write("> **Why empty?** Active IT/data solicitations are not present in the current intake.\n")
            f.write("> Toronto, NYC, and LA portals show primarily construction/infrastructure contracts.\n")
            f.write("> To find relevant RFPs: add SAM.gov API key and re-run Phase 1 scraping.\n\n")

        # Section 3: Open Grants
        f.write("## Grant Opportunities (Grants/SBIR/Research Programs)\n\n")
        if open_grants:
            f.write("| Source | Title | Score | Deadline | Days | Type |\n")
            f.write("|--------|-------|-------|----------|------|------|\n")
            for r in open_grants[:30]:
                title = r.get("title", "")[:55]
                cd, days = deadline_str(r)
                otype = r.get("opportunity_type", "—")[:20]
                f.write(f"| {r['source_id']} | {title} | {r['score']} | {cd} | {days} | {otype} |\n")
            f.write(f"\n**Summary:** {len(open_grants)} open grant programs available.\n\n")
        else:
            f.write("*No open grant opportunities above the threshold at this time.*\n\n")
            f.write("> **Note:** grants.gov listings have title-only data; descriptions require portal access.\n\n")

        # Section 4: Market Intelligence (NSF Awards)
        f.write("## Market Intelligence (NSF Award History & Spending Data)\n\n")
        if market_intel:
            f.write("These are **awarded** (completed/active) research grants -- not open competitions.\n")
            f.write("Use them to identify research trends, potential partners, and incumbent awardees.\n\n")
            f.write("### Recent Relevant NSF Awards\n\n")
            f.write("| Title | Score | Awardee | Program | Amount |\n")
            f.write("|-------|-------|---------|---------|--------|\n")
            for r in market_intel[:20]:
                src = r["source_id"]
                oid = r["opportunity_id"]
                title = r.get("title", "")[:55]
                score = r.get("score", 0)
                raw = load_json(INTAKE_DIR / src / oid / "raw_data.json") or {}
                nested = raw.get("raw_data", {})
                if isinstance(nested, dict):
                    awardee = nested.get("awardeeName", nested.get("awardee", ""))[:35]
                    program = nested.get("fundProgramName", nested.get("program", ""))[:30]
                    amount = nested.get("estimatedTotalAmt", "")
                    amount_str = f"${int(float(amount)):,}" if amount else "—"
                else:
                    awardee = raw.get("issuing_body", "")[:35]
                    program = ""
                    amount_str = "—"
                f.write(f"| {title} | {score} | {awardee} | {program} | {amount_str} |\n")

            f.write(f"\n**Use Case:** {len(market_intel)} awards shown. These demonstrate active federal")
            f.write(" research investment in your domain.\n")
            f.write("Monitor these programs for follow-on SBIR/STTR opportunities.\n\n")
        else:
            f.write("*No market intelligence data above the threshold.*\n\n")

        # Section 5: Summary
        f.write("---\n\n## Summary\n\n")
        f.write(f"- **Total Opportunities Evaluated:** {total_scored + total_expired}\n")
        f.write(f"  - Active (scored): {total_scored}\n")
        f.write(f"  - Expired/past-deadline: {total_expired}\n")
        f.write(f"- **Relevant Matches (Score >={MIN_SCORE}):** {len(results)}\n")
        f.write(f"  - Urgent solicitations (<=7 days): {urgent_cnt}\n")
        f.write(f"  - Active solicitations: {len(all_solicitations)}\n")
        f.write(f"  - Open grants: {len(open_grants)}\n")
        f.write(f"  - Market intelligence (NSF/USASpending awards): {len(market_intel)}\n")
        if top_opp:
            f.write(f"- **Top Scoring Opportunity:** {top_opp.get('title','')[:80]} (Score: {top_opp.get('score',0)}/10)\n")

        f.write("""
## Next Steps

1. **Urgent Opportunities:** Review submission requirements immediately; contact agencies for clarification if needed
2. **Active Procurements:** Prepare capability statements and technical submissions
3. **Grants:** Identify lead applicant; review funding terms and compliance requirements
4. **Market Intelligence:** Review relevant federal awards for SBIR/STTR follow-on opportunities
5. **Expand Coverage:** Add a SAM.gov API key and re-run Phase 1 to capture more US federal procurements

---

*RFPeer Phase 2 Evaluation Complete*
*For Phase 1 (scraping) details, see CLAUDE.md*
""")

    print(f"[{datetime.now().strftime('%H:%M:%S')}] REPORT.md written")
    print(f"\n{'='*60}")
    print("REPORT GENERATION COMPLETE")
    print(f"  Relevant opportunities:  {len(results)}")
    print(f"    - Urgent solicitations: {urgent_cnt}")
    print(f"    - Active solicitations: {len(all_solicitations)}")
    print(f"    - Open grants:          {len(open_grants)}")
    print(f"    - Market intelligence:  {len(market_intel)}")
    print(f"  Output: {report_path}")
    print(f"{'='*60}")


if __name__ == "__main__":
    generate()
