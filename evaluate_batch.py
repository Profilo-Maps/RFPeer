"""
RFPeer Phase 2 — Batch API Evaluation
Uses Anthropic Batch API (50% cost savings) with claude-sonnet-4-6.
Run: uv run python evaluate_batch.py
"""
import json
import math
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request
from dotenv import load_dotenv

from rfpeer.config import get_priority_programs

load_dotenv()

# ── Configuration ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
INTAKE_DIR = BASE_DIR / Path(os.environ.get("INTAKE_DIR", "./intake"))
OUTPUT_DIR = BASE_DIR / Path(os.environ.get("OUTPUT_DIR", "./output"))
MIN_SCORE = int(os.environ.get("MIN_SCORE", "6"))
MODEL = "claude-sonnet-4-6"
MAX_PDF_CHARS = 8000   # truncate pdf_text to keep tokens reasonable
MAX_DESC_CHARS = 3000
SCORED_AT = datetime.now(timezone.utc).isoformat()
TODAY = datetime.now(timezone.utc).date()
MARKET_INTEL_SOURCES = {"nsf_awards", "nsf", "usaspending"}
CANADA_SOURCES = {"toronto", "bc_province", "ontario", "canada_open", "canada_grants", "canada_contracts"}
US_SOURCES = {"grants_gov", "usaspending", "nsf_awards", "nsf", "sam_gov",
              "la_data", "nyc_data", "nyc_checkbook", "sf_data", "sd_data", "ny_state"}
BATCH_CHUNK_SIZE = 200  # requests per sub-batch (avoids oversized HTTP payloads)
BATCH_STATE_FILE = BASE_DIR / "intake" / ".batch_state.json"

# ── Business profile ───────────────────────────────────────────────────────────
_PROFILE_PATH = BASE_DIR / "profile.md"
if not _PROFILE_PATH.exists():
    sys.exit(
        "ERROR: profile.md not found.\n"
        "Copy profile.example.md to profile.md and customize it with your business profile:\n"
        "  cp profile.example.md profile.md"
    )
_profile = _PROFILE_PATH.read_text(encoding="utf-8")

_SCORING_AND_FORMAT = """
## Scoring Scale (1–10)

| Score | Meaning |
|-------|---------|
| 9–10  | Perfect match — directly addresses core capabilities |
| 7–8   | Strong match — clear relevance to a major business area |
| 5–6   | Moderate match — touches relevant domain, may need adaptation |
| 3–4   | Weak match — tangentially related |
| 1–2   | Very weak — minimal relevance |
| 0     | No match or excluded |

## Output Format

Respond with ONLY a JSON object (no markdown, no explanation):
{
  "score": <integer 0-10>,
  "reason": "<1-2 sentence explanation>",
  "key_match": ["<keyword1>", "<keyword2>"],
  "opportunity_type": "<RFP|Grant|SBIR|SBIR Phase I|SBIR Phase II|STTR|Tender|RFQ|Dataset|Research Award|USASpending Award|Unknown>",
  "summary": "<1-2 sentence neutral description of what the opportunity is>"
}"""

SYSTEM_PROMPT = (
    "You are an expert procurement analyst evaluating government RFP and grant opportunities.\n\n"
    + _profile
    + _SCORING_AND_FORMAT
)


def ts():
    return datetime.now().strftime("%H:%M:%S")


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def load_text(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def get_days_until_close(close_date_str):
    if not close_date_str:
        return None
    for fmt in ["%Y-%m-%d", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y"]:
        try:
            dt = datetime.strptime(close_date_str[:19], fmt[:len(close_date_str)])
            return (dt.date() - TODAY).days
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(close_date_str.replace("Z", "+00:00"))
        return (dt.date() - TODAY).days
    except Exception:
        return None


def compute_urgency(days_until_close, close_date):
    if not close_date:
        return "UNKNOWN"
    if days_until_close is None:
        return "UNKNOWN"
    if days_until_close < 0:
        return "EXPIRED"
    elif days_until_close <= 7:
        return "HIGH"
    elif days_until_close <= 30:
        return "MEDIUM"
    else:
        return "LOW"


def write_score_result(path, score, reason, key_match, opp_type, summary):
    result = {
        "relevant": score >= MIN_SCORE,
        "score": score,
        "reason": reason,
        "key_match": key_match,
        "opportunity_type": opp_type,
        "summary": summary[:500],
        "scored_at": SCORED_AT,
        "min_score_threshold": MIN_SCORE,
        "passes_threshold": score >= MIN_SCORE,
    }
    with open(path / "score_result.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    return result


def write_summary_md(path, title, source_id, opp_id, close_date, days_until_close,
                     urgency, opp_type, score, reason, key_match, summary):
    days_str = f"{days_until_close} days" if days_until_close is not None else "unknown"
    key_lines = "\n".join(f"- {k}" for k in key_match) if key_match else "- (general technology)"
    md = f"""# {title}

**Source:** {source_id} | **ID:** {opp_id}
**Deadline:** {close_date or 'Unknown'} ({days_str})
**Urgency:** {urgency}
**Type:** {opp_type}

## Relevance Score: {score}/10

{reason}

## Key Matches
{key_lines}

## Opportunity Summary

{summary}

---
*Scored on {SCORED_AT} | Threshold: {MIN_SCORE}*
"""
    with open(path / "summary.md", "w", encoding="utf-8") as f:
        f.write(md)


def copy_to_output(intake_path, output_path):
    output_path.mkdir(parents=True, exist_ok=True)
    for fname in ["raw_data.json", "pdf_text.txt"]:
        src = intake_path / fname
        if src.exists():
            shutil.copy2(src, output_path / fname)
    docs_src = intake_path / "docs"
    if docs_src.exists():
        shutil.copytree(docs_src, output_path / "docs", dirs_exist_ok=True)


def build_user_message(raw_data, pdf_text):
    title = raw_data.get("title", "") or ""
    description = raw_data.get("description", "") or ""

    # Pull extra fields from nested raw_data
    nested = raw_data.get("raw_data", {})
    if isinstance(nested, dict):
        for field in ["abstract", "abstractText", "notes", "additional_description_1",
                      "short_title", "category_description", "category"]:
            val = nested.get(field, "")
            if isinstance(val, str) and val:
                description += " " + val

    description = description[:MAX_DESC_CHARS]
    pdf_excerpt = pdf_text[:MAX_PDF_CHARS] if pdf_text else ""

    parts = [f"**Title:** {title}"]
    if description.strip():
        parts.append(f"**Description:** {description.strip()}")
    if pdf_excerpt.strip():
        parts.append(f"**Document Text (excerpt):**\n{pdf_excerpt.strip()}")

    return "\n\n".join(parts)


def build_batch_requests(opportunities):
    """Return list of (custom_id, meta) tuples and batch Request objects."""
    requests = []
    meta = {}  # custom_id -> {source_id, opportunity_id, opp_path, raw_data, close_date, ...}

    for opp in opportunities:
        source_id = opp["source_id"]
        opp_id = opp["opportunity_id"]
        opp_path = opp["path"]
        raw_data = opp["raw_data"]
        pdf_text = opp["pdf_text"]
        close_date = opp["close_date"]
        days_until_close = opp["days_until_close"]
        urgency = opp["urgency"]
        custom_id = f"{source_id}__{opp_id}"

        user_content = build_user_message(raw_data, pdf_text)

        requests.append(Request(
            custom_id=custom_id,
            params=MessageCreateParamsNonStreaming(
                model=MODEL,
                max_tokens=512,
                system=[{
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }],
                messages=[{"role": "user", "content": user_content}],
            )
        ))

        meta[custom_id] = {
            "source_id": source_id,
            "opportunity_id": opp_id,
            "opp_path": opp_path,
            "raw_data": raw_data,
            "close_date": close_date,
            "days_until_close": days_until_close,
            "urgency": urgency,
        }

    return requests, meta


def collect_opportunities():
    """Load manifest and return list of unscored, non-expired opportunities."""
    manifest_path = INTAKE_DIR / "manifest.json"
    if not manifest_path.exists():
        print(f"[{ts()}] ERROR: {manifest_path} not found")
        return [], []

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    all_opps = manifest.get("opportunities", [])
    total = len(all_opps)
    print(f"[{ts()}] Scanning {total} opportunities from manifest...")

    to_score = []
    skipped = []
    expired_written = []
    source_counts = {}  # source_id -> count queued

    for i, opp in enumerate(all_opps):
        if i > 0 and i % 500 == 0:
            print(f"[{ts()}]   Scanned {i}/{total}... ({len(to_score)} queued, {len(skipped)} pre-scored, {len(expired_written)} expired)")

        source_id = opp.get("source_id", "")
        opp_id = opp.get("opportunity_id", "")
        opp_path_str = opp.get("path", "").replace("\\", "/")
        opp_path = BASE_DIR / opp_path_str
        if not opp_path.exists():
            opp_path = INTAKE_DIR / source_id / opp_id
        if not opp_path.exists():
            continue

        raw_data = load_json(opp_path / "raw_data.json")
        if not raw_data:
            continue

        status = load_json(opp_path / "status.json") or {}

        # Skip already scored
        if status.get("scored") is True:
            skipped.append(opp_id)
            continue

        close_date = raw_data.get("close_date", "") or status.get("close_date", "")
        # Fallback: recover dates from nested raw API record (handles field-name mismatches)
        if not close_date:
            nested = raw_data.get("raw_data", {})
            if isinstance(nested, dict):
                close_date = (
                    nested.get("closedate", "")        # LA RAMPLA
                    or nested.get("closeDate", "")
                    or nested.get("expDate", "")        # NSF awards
                    or nested.get("expirationDate", "")
                    or nested.get("due_date", "")
                    or nested.get("duedate", "")
                    or ""
                )
        days_until_close = get_days_until_close(close_date)
        if days_until_close is None:
            days_until_close = status.get("days_until_close")
        urgency = compute_urgency(days_until_close, close_date)

        # Skip expired (write score=0 immediately, no batch needed)
        if urgency == "EXPIRED" and source_id not in MARKET_INTEL_SOURCES:
            write_score_result(
                opp_path, 0, "Opportunity deadline has passed.", [], "Unknown", ""
            )
            status["scored"] = True
            status["score"] = 0
            with open(opp_path / "status.json", "w", encoding="utf-8") as f:
                json.dump(status, f, indent=2)
            expired_written.append(opp_id)
            continue

        pdf_text = load_text(opp_path / "pdf_text.txt")
        source_counts[source_id] = source_counts.get(source_id, 0) + 1

        to_score.append({
            "source_id": source_id,
            "opportunity_id": opp_id,
            "path": opp_path,
            "raw_data": raw_data,
            "pdf_text": pdf_text,
            "close_date": close_date,
            "days_until_close": days_until_close,
            "urgency": urgency,
        })

    print(f"[{ts()}] Manifest scan complete:")
    print(f"[{ts()}]   To score:    {len(to_score)}")
    print(f"[{ts()}]   Pre-scored:  {len(skipped)}")
    print(f"[{ts()}]   Expired:     {len(expired_written)}")
    if source_counts:
        breakdown = "  |  ".join(f"{src}: {n}" for src, n in sorted(source_counts.items()))
        print(f"[{ts()}]   By source:   {breakdown}")
    return to_score, skipped


def process_results(batch_id, meta, client):
    """Stream results, write files, return list of relevant result dicts."""
    relevant_results = []
    scored = 0
    errors = 0
    total = len(meta)

    for result in client.messages.batches.results(batch_id):
        custom_id = result.custom_id
        m = meta.get(custom_id)
        if not m:
            continue

        source_id = m["source_id"]
        opp_id = m["opportunity_id"]
        opp_path = m["opp_path"]
        raw_data = m["raw_data"]
        close_date = m["close_date"]
        days_until_close = m["days_until_close"]
        urgency = m["urgency"]
        title = raw_data.get("title", opp_id)

        if result.result.type != "succeeded":
            err = getattr(result.result, "error", "unknown")
            print(f"[{ts()}] ERROR {custom_id}: {err}")
            errors += 1
            continue

        # Parse Claude's JSON response
        text = next(
            (b.text for b in result.result.message.content if b.type == "text"), ""
        )
        # Strip any accidental markdown fences
        text = re.sub(r"^```[a-z]*\n?", "", text.strip())
        text = re.sub(r"\n?```$", "", text.strip())

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            # Fallback: score 0
            print(f"[{ts()}] PARSE ERROR for {custom_id}, assigning score=0")
            parsed = {"score": 0, "reason": "Parse error", "key_match": [],
                      "opportunity_type": "Unknown", "summary": title}
            errors += 1

        score = int(parsed.get("score", 0))
        reason = parsed.get("reason", "")
        key_match = parsed.get("key_match", [])
        opp_type = parsed.get("opportunity_type", "Unknown")
        summary = parsed.get("summary", "")

        scored += 1
        if scored % 100 == 0:
            pct = int(scored / total * 100) if total else 0
            print(f"[{ts()}]   {scored}/{total} ({pct}%) processed | {len(relevant_results)} relevant so far")

        if score >= MIN_SCORE:
            print(f"[{ts()}]   ★ [{score}/10] {title[:70]} ({source_id})")
            # Copy to output and write files there
            output_path = OUTPUT_DIR / source_id / opp_id
            copy_to_output(opp_path, output_path)
            write_score_result(output_path, score, reason, key_match, opp_type, summary)
            write_summary_md(
                output_path, title, source_id, opp_id,
                close_date, days_until_close, urgency,
                opp_type, score, reason, key_match, summary
            )
            relevant_results.append({
                "source_id": source_id,
                "opportunity_id": opp_id,
                "title": title,
                "score": score,
                "reason": reason,
                "key_match": key_match,
                "opportunity_type": opp_type,
                "summary": summary,
                "urgency": urgency,
                "open_date": raw_data.get("open_date", ""),
                "close_date": close_date,
                "days_until_close": days_until_close,
                "url": raw_data.get("url", ""),
            })
        else:
            # Write score_result to intake only (audit trail)
            write_score_result(opp_path, score, reason, key_match, opp_type, summary)

        # Mark scored in status.json
        status = load_json(opp_path / "status.json") or {}
        status["scored"] = True
        status["score"] = score
        with open(opp_path / "status.json", "w", encoding="utf-8") as f:
            json.dump(status, f, indent=2)

    print(f"[{ts()}] Processing complete: {scored} scored | {errors} errors | "
          f"{len(relevant_results)} above threshold (≥{MIN_SCORE})")
    return relevant_results


def _country_of(r):
    src = r.get("source_id", "")
    if src in CANADA_SOURCES:
        return "canada"
    if src in US_SOURCES:
        return "us"
    return "other"


def write_report(results, scored_count, expired_count):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    relevant_count = len(results)

    def sort_days(r):
        d = r.get("days_until_close")
        return d if d is not None else 9999

    def title_cell(r, max_len=60):
        raw = r.get("title", r.get("opportunity_id", ""))
        title = raw[:max_len] + ("…" if len(raw) > max_len else "")
        url = r.get("url", "") or ""
        # Fix Python 2 dict serialization artifacts: {u'en': u'http://...', u'fr': ...}
        if url.startswith("{"):
            en_match = re.search(r"'en':\s*u?'([^']+)'", url)
            url = en_match.group(1) if en_match else ""
        return f"[{title}]({url})" if url else title

    urgency_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "UNKNOWN": 3}
    solicitation_types = {"RFP", "RFQ", "Tender", "REOI", "RFI", "Solicitation",
                          "Notice", "IFB", "EOI", "Request", "Opportunity"}
    grant_types = {"Grant", "Research Award", "USASpending Award",
                   "Cooperative Agreement", "SBIR", "STTR"}

    def is_solicitation(r):
        t = r.get("opportunity_type", "")
        return any(s.lower() in t.lower() for s in solicitation_types)

    def is_grant(r):
        t = r.get("opportunity_type", "")
        src = r.get("source_id", "")
        return any(g.lower() in t.lower() for g in grant_types) or \
               src in {"grants_gov", "nsf_awards", "nsf", "usaspending"}

    def is_dataset(r):
        return r.get("opportunity_type", "").lower() == "dataset"

    def is_intel(r):
        return r.get("source_id") in MARKET_INTEL_SOURCES

    def fmt_date(d):
        """Normalize date string to YYYY-MM-DD, stripping time component."""
        if not d:
            return "—"
        s = str(d).strip()
        # ISO with time: 2024-09-28T08:30:01.000 → 2024-09-28
        if "T" in s:
            return s[:10]
        # MM/DD/YYYY → YYYY-MM-DD
        if len(s) == 10 and s[2] == "/" and s[5] == "/":
            m2, d2, y = s[:2], s[3:5], s[6:]
            return f"{y}-{m2}-{d2}"
        return s[:10]

    def write_country_sections(f, subset, flag):
        intel = sorted([r for r in subset if is_intel(r) or is_dataset(r)],
                       key=lambda r: -r.get("score", 0))
        active = [r for r in subset if not is_intel(r) and not is_dataset(r)]

        urgent = sorted([r for r in active if r.get("urgency") == "HIGH"], key=sort_days)
        known = [r for r in active if r.get("urgency") in ("MEDIUM", "LOW")]
        unknown = [r for r in active if r.get("urgency") == "UNKNOWN"]

        urgent_sol = [r for r in urgent if is_solicitation(r)]
        known_sol = sorted([r for r in known if is_solicitation(r)],
                           key=lambda r: (urgency_order.get(r.get("urgency", "UNKNOWN"), 3), sort_days(r)))
        all_sol = sorted(urgent_sol + known_sol,
                         key=lambda r: (urgency_order.get(r.get("urgency", "UNKNOWN"), 3), sort_days(r)))

        known_grants = sorted([r for r in known if is_grant(r)],
                              key=lambda r: (-r.get("score", 0), sort_days(r)))
        urgent_grants = [r for r in urgent if is_grant(r)]
        all_grants = sorted(
            list({r["opportunity_id"]: r for r in urgent_grants + known_grants}.values()),
            key=lambda r: (-r.get("score", 0), sort_days(r))
        )

        unknown_sol = sorted([r for r in unknown if is_solicitation(r)], key=lambda r: -r.get("score", 0))
        unknown_grants = sorted([r for r in unknown if is_grant(r)], key=lambda r: -r.get("score", 0))
        unknown_all = sorted(unknown_sol + unknown_grants, key=lambda r: -r.get("score", 0))

        # Urgent
        f.write(f"### {flag} Urgent — Deadlines Within 7 Days\n\n")
        if urgent:
            f.write("| Source | Title | Score | Posted | Deadline | Days | Type |\n")
            f.write("|--------|-------|-------|--------|----------|------|------|\n")
            for r in urgent:
                days = r.get("days_until_close", "—")
                deadline = fmt_date(r.get("close_date", ""))
                posted = fmt_date(r.get("open_date", ""))
                otype = r.get("opportunity_type", "—")[:20]
                f.write(f"| {r['source_id']} | {title_cell(r)} | {r['score']} | {posted} | {deadline} | {days} | {otype} |\n")
            f.write("\n")
        else:
            f.write("*No urgent opportunities.*\n\n")

        # Solicitations
        f.write(f"### {flag} Active Solicitations (RFP/RFQ/Tender)\n\n")
        if all_sol:
            f.write("| Source | Title | Score | Urgency | Posted | Deadline | Days | Type |\n")
            f.write("|--------|-------|-------|---------|--------|----------|------|------|\n")
            for r in all_sol:
                days_str = str(r["days_until_close"]) if r.get("days_until_close") is not None else "—"
                deadline = fmt_date(r.get("close_date", ""))
                posted = fmt_date(r.get("open_date", ""))
                otype = r.get("opportunity_type", "—")[:20]
                f.write(f"| {r['source_id']} | {title_cell(r)} | {r['score']} | {r.get('urgency','—')} | {posted} | {deadline} | {days_str} | {otype} |\n")
            f.write(f"\n*{len(all_sol)} active solicitations.*\n\n")
        else:
            f.write("*No active solicitations with known deadlines.*\n\n")

        # Grants
        f.write(f"### {flag} Grants / SBIR / Research\n\n")
        if all_grants:
            f.write("| Source | Title | Score | Posted | Deadline | Days | Type |\n")
            f.write("|--------|-------|-------|--------|----------|------|------|\n")
            for r in all_grants[:30]:
                days_str = str(r["days_until_close"]) if r.get("days_until_close") is not None else "—"
                deadline = fmt_date(r.get("close_date", ""))
                posted = fmt_date(r.get("open_date", ""))
                otype = r.get("opportunity_type", "—")[:20]
                f.write(f"| {r['source_id']} | {title_cell(r)} | {r['score']} | {posted} | {deadline} | {days_str} | {otype} |\n")
            f.write(f"\n*{len(all_grants)} grant opportunities.*\n\n")
        else:
            f.write("*No grant opportunities with known deadlines.*\n\n")

        # Unknown deadline
        f.write(f"### {flag} Open Opportunities — Deadline Unknown\n\n")
        if unknown_all:
            f.write("*No published deadline — verify status before applying.*\n\n")
            f.write("| Source | Title | Score | Posted | Type |\n")
            f.write("|--------|-------|-------|--------|------|\n")
            for r in unknown_all:
                posted = fmt_date(r.get("open_date", ""))
                otype = r.get("opportunity_type", "—")[:20]
                f.write(f"| {r['source_id']} | {title_cell(r)} | {r['score']} | {posted} | {otype} |\n")
            f.write(f"\n*{len(unknown_all)} opportunities with unknown deadlines.*\n\n")
        else:
            f.write("*No open opportunities with unknown deadlines.*\n\n")

        # Market Intel
        f.write(f"### {flag} Market Intelligence\n\n")
        if intel:
            awards = [r for r in intel if not is_dataset(r)]
            datasets = [r for r in intel if is_dataset(r)]
            if awards:
                f.write("**Research Awards & Spending**\n\n")
                f.write("| Source | Title | Score |\n")
                f.write("|--------|-------|-------|\n")
                for r in awards[:20]:
                    f.write(f"| {r['source_id']} | {title_cell(r, max_len=120)} | {r['score']} |\n")
                f.write("\n")
            if datasets:
                f.write("**Relevant Government Datasets**\n\n")
                f.write("| Source | Title | Score |\n")
                f.write("|--------|-------|-------|\n")
                for r in datasets[:20]:
                    f.write(f"| {r['source_id']} | {title_cell(r, max_len=120)} | {r['score']} |\n")
                f.write("\n")
        else:
            f.write("*No market intelligence data above the threshold.*\n\n")

    canada = [r for r in results if _country_of(r) == "canada"]
    us = [r for r in results if _country_of(r) == "us"]
    other = [r for r in results if _country_of(r) == "other"]

    top = max(results, key=lambda r: r.get("score", 0)) if results else None
    urgent_cnt = len([r for r in results if r.get("urgency") == "HIGH"])
    medium_cnt = len([r for r in results if r.get("days_until_close") is not None and 8 <= r["days_until_close"] <= 30])
    long_cnt = len([r for r in results if r.get("days_until_close") is not None and r["days_until_close"] > 30])
    unknown_cnt = len([r for r in results if r.get("urgency") == "UNKNOWN"])

    # ── index.csv ──────────────────────────────────────────────────────────────
    with open(OUTPUT_DIR / "index.csv", "w", encoding="utf-8") as f:
        f.write("source_id,opportunity_id,title,score,urgency,close_date,days_until_close,opportunity_type,url\n")
        for r in sorted(results, key=lambda r: -r.get("score", 0)):
            title = r.get("title", "")[:80].replace(",", ";")
            f.write(f"{r['source_id']},{r['opportunity_id']},{title},"
                    f"{r['score']},{r.get('urgency','UNKNOWN')},"
                    f"{r.get('close_date','')},{r.get('days_until_close','')},"
                    f"{r.get('opportunity_type','')},{r.get('url','')}\n")

    # ── REPORT.md ──────────────────────────────────────────────────────────────
    with open(OUTPUT_DIR / "REPORT.md", "w", encoding="utf-8") as f:
        f.write(f"""# RFPeer — Multi-Jurisdiction Opportunity Report

**Report Generated:** {SCORED_AT}
**Opportunities Evaluated:** {scored_count + expired_count}
**Opportunities Scored (active):** {scored_count}
**Relevant Opportunities (≥{MIN_SCORE}):** {relevant_count} ({len(canada)} Canada / {len(us)} US{f" / {len(other)} other" if other else ""})
**Model:** {MODEL} (Batch API)
**Threshold:** Score ≥ {MIN_SCORE}

<details>
<summary>Scoring Criteria (System Prompt)</summary>

```
{SYSTEM_PROMPT}
```

</details>

---

""")

        f.write("## Canada\n\n")
        if canada:
            write_country_sections(f, canada, "Canada")
        else:
            f.write("*No relevant Canadian opportunities above the threshold.*\n\n")

        f.write("---\n\n## United States\n\n")
        if us:
            write_country_sections(f, us, "US")
        else:
            f.write("*No relevant US opportunities above the threshold.*\n\n")

        if other:
            f.write("---\n\n## Other\n\n")
            write_country_sections(f, other, "Other")

        f.write("---\n\n## Summary\n\n")
        f.write(f"- **Total Evaluated:** {scored_count + expired_count}\n")
        f.write(f"- **Relevant (≥{MIN_SCORE}):** {relevant_count} — {len(canada)} Canada / {len(us)} US\n")
        f.write(f"  - Urgent (≤7 days): {urgent_cnt}\n")
        f.write(f"  - Medium-term (8–30 days): {medium_cnt}\n")
        f.write(f"  - Long-term (31+ days): {long_cnt}\n")
        f.write(f"  - Unknown deadline: {unknown_cnt}\n")
        if top:
            f.write(f"- **Top Match:** {top.get('title','')[:80]} (Score: {top['score']}/10)\n")
        f.write("""
## Next Steps

1. **Urgent:** Review submission requirements immediately
2. **Solicitations:** Prepare capability statements and technical submissions
3. **Grants:** Identify lead applicant; review funding terms and compliance requirements
4. **Unknown Deadline:** Verify status before applying
5. **Market Intelligence:** Monitor for repeat opportunities and emerging demand patterns

---

""")

        # Priority programs are user-curated in the targeting config (targeting.toml).
        programs = get_priority_programs()
        if programs:
            f.write("## Priority Programs — Manual Monitoring Required\n\n")
            f.write("*High-relevance programs not in scraped sources. Verify directly before applying.*\n\n")
            f.write("| Program | Agency | Award Range | Next Deadline | Eligibility | Fit |\n")
            f.write("|---------|--------|-------------|---------------|-------------|-----|\n")
            for p in programs:
                f.write(
                    f"| {p.get('program', '')} | {p.get('agency', '')} | {p.get('award_range', '')} | "
                    f"{p.get('deadline', '')} | {p.get('eligibility', '')} | {p.get('fit', '')} |\n"
                )
            f.write("\n---\n\n")

        f.write("*RFPeer Phase 2 Evaluation Complete — Batch API*\n")
        f.write("*For Phase 1 (scraping) details, see CLAUDE.md*\n")


def submit_with_retry(client, chunk, chunk_idx, total_chunks, max_retries=3):
    """Submit one sub-batch, retrying on connection errors."""
    for attempt in range(1, max_retries + 1):
        try:
            batch = client.messages.batches.create(requests=chunk)
            print(f"[{ts()}]   Sub-batch {chunk_idx}/{total_chunks} submitted: {batch.id} ({len(chunk)} requests)")
            return batch
        except anthropic.APIConnectionError as e:
            if attempt == max_retries:
                raise
            wait = 5 * attempt
            print(f"[{ts()}]   Sub-batch {chunk_idx} connection error (attempt {attempt}/{max_retries}), retrying in {wait}s: {e}")
            time.sleep(wait)


def save_batch_state(batch_ids, scored_count):
    BATCH_STATE_FILE.write_text(json.dumps({
        "batch_ids": batch_ids,
        "scored_count": scored_count,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }, indent=2))


def load_batch_state():
    if BATCH_STATE_FILE.exists():
        return json.loads(BATCH_STATE_FILE.read_text())
    return None


def collect_results(client, batch_ids, meta):
    """Check batch status. If all ended, collect results. Otherwise report pending."""
    statuses = [client.messages.batches.retrieve(bid) for bid in batch_ids]
    pending = [b for b in statuses if b.processing_status != "ended"]

    if pending:
        total = sum(
            b.request_counts.succeeded + b.request_counts.errored +
            b.request_counts.canceled + b.request_counts.expired +
            b.request_counts.processing
            for b in statuses
        )
        done = total - sum(b.request_counts.processing for b in statuses)
        pct = int(done / total * 100) if total else 0
        print(f"[{ts()}] {len(statuses) - len(pending)}/{len(statuses)} batches complete "
              f"({pct}% — {done}/{total} requests done)")
        print(f"[{ts()}] Still processing. Run again to collect results when complete.")
        return None

    print(f"[{ts()}] All {len(statuses)} batches complete. Collecting results...")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    relevant_results = []
    for batch in statuses:
        relevant_results.extend(process_results(batch.id, meta, client))
    return relevant_results


def generate_report_from_output():
    """Reconstruct results from existing output files and regenerate REPORT.md (no API calls)."""
    if not OUTPUT_DIR.exists():
        print(f"ERROR: {OUTPUT_DIR} not found")
        return
    results = []
    for score_file in sorted(OUTPUT_DIR.glob("*/*/score_result.json")):
        opp_dir = score_file.parent
        source_id = opp_dir.parent.name
        opp_id = opp_dir.name
        score_data = load_json(score_file)
        raw_data = load_json(opp_dir / "raw_data.json")
        if not score_data or not raw_data:
            continue
        score = score_data.get("score", 0)
        if score < MIN_SCORE:
            continue
        close_date = raw_data.get("close_date", "") or ""
        if not close_date:
            nested = raw_data.get("raw_data", {})
            if isinstance(nested, dict):
                close_date = (
                    nested.get("closedate", "")
                    or nested.get("closeDate", "")
                    or nested.get("expDate", "")
                    or nested.get("expirationDate", "")
                    or nested.get("due_date", "")
                    or nested.get("duedate", "")
                    or ""
                )
        days_until_close = get_days_until_close(close_date)
        urgency = compute_urgency(days_until_close, close_date)
        results.append({
            "source_id": source_id,
            "opportunity_id": opp_id,
            "title": raw_data.get("title", opp_id),
            "score": score,
            "reason": score_data.get("reason", ""),
            "key_match": score_data.get("key_match", []),
            "opportunity_type": score_data.get("opportunity_type", "Unknown"),
            "summary": score_data.get("summary", ""),
            "open_date": raw_data.get("open_date", ""),
            "urgency": urgency,
            "close_date": close_date,
            "days_until_close": days_until_close,
            "url": raw_data.get("url", ""),
        })
    print(f"[{ts()}] Loaded {len(results)} relevant opportunities from {OUTPUT_DIR}")
    write_report(results, len(results), 0)
    print(f"[{ts()}] Report written to {OUTPUT_DIR / 'REPORT.md'}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="RFPeer Phase 2 — Batch API Evaluation")
    parser.add_argument("--report-only", action="store_true",
                        help="Regenerate REPORT.md from existing output files (no API calls)")
    args = parser.parse_args()

    if args.report_only:
        generate_report_from_output()
        return

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY not set in environment or .env")
        return

    client = anthropic.Anthropic(api_key=api_key)
    print(f"[{ts()}] RFPeer Phase 2 — Batch API Evaluation")
    print(f"[{ts()}] Model: {MODEL} | MIN_SCORE={MIN_SCORE} | Output={OUTPUT_DIR}")

    # ── Resume: pending batches from a previous run ─────────────────────────
    state = load_batch_state()
    if state:
        print(f"[{ts()}] Resuming {len(state['batch_ids'])} pending batch(es) from {state['submitted_at']}")
        to_score, _ = collect_opportunities()
        _, meta = build_batch_requests(to_score) if to_score else ([], {})
        relevant_results = collect_results(client, state["batch_ids"], meta)
        if relevant_results is None:
            return  # still processing
        BATCH_STATE_FILE.unlink(missing_ok=True)
        write_report(relevant_results, state["scored_count"], 0)
        report_path = OUTPUT_DIR / "REPORT.md"
        print(f"\n{'='*60}")
        print(f"EVALUATION COMPLETE")
        print(f"  Total scored:     {state['scored_count']}")
        print(f"  Relevant (≥{MIN_SCORE}):    {len(relevant_results)}")
        print(f"  Report:           {report_path}")
        print(f"{'='*60}")
        return

    # ── Submit: fresh run ────────────────────────────────────────────────────
    to_score, _ = collect_opportunities()
    if not to_score:
        print(f"[{ts()}] Nothing to score.")
        return

    scored_count = len(to_score)
    print(f"[{ts()}] Building {scored_count} batch requests...")
    all_requests, meta = build_batch_requests(to_score)

    n_chunks = math.ceil(len(all_requests) / BATCH_CHUNK_SIZE)
    chunk_size = math.ceil(len(all_requests) / n_chunks)
    chunks = [all_requests[i:i + chunk_size]
              for i in range(0, len(all_requests), chunk_size)]
    total_chunks = len(chunks)
    print(f"[{ts()}] Submitting {total_chunks} sub-batch(es) of ~{chunk_size} requests each...")

    batch_ids = []
    for i, chunk in enumerate(chunks, 1):
        batch = submit_with_retry(client, chunk, i, total_chunks)
        if batch is None:
            raise RuntimeError(f"Sub-batch {i} failed to submit after all retries")
        batch_ids.append(batch.id)
        if i < total_chunks:
            time.sleep(1)

    save_batch_state(batch_ids, scored_count)
    print(f"[{ts()}] All sub-batches submitted. Batch IDs saved to {BATCH_STATE_FILE.name}")
    print(f"[{ts()}] Batches typically complete within 1 hour.")
    print(f"[{ts()}] Run 'uv run python evaluate_batch.py' again to collect results.")


if __name__ == "__main__":
    main()
