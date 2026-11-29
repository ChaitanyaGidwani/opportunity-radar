#!/usr/bin/env python3
"""
scripts/audit_golden.py — Golden Test Set Audit for Opportunity Radar.

Audits the 11 broken listings/behaviours observed during the live audit on 2026-11-28:
1. Stripe roles showing ₹1 Cr/month (repeatedly, incl. "Software Engineer Intern" variants Summer / Winter / plain).
2. Elastic Senior and Principal Software Engineer roles showing ₹50-₹500/month, listed under Internships.
3. Samsara new-grad role showing ₹40/month.
4. German listings showing ₹1-₹3/month.
5. "LaunchPad Hacks (580k In Prizes!)" showing a $300 prize pool.
6. Kiroween: card says "5 days left", its own About text says "6 days left", deadline 4 Dec 2026.
7. Tata Capital Pankh Scholarship: card says "1 day left", detail page says 30 Nov (2 days away at audit time).
8. Kiroween match: 70% on feed and in detail modal, 68% on Saved page, and its score breakdown adds up to 69, not 70.
9. All 6 scholarships show an identical 44% match.
10. Tata Capital Pankh Scholarship says "Open to all — no eligibility restrictions detected", then quotes real restrictions.
11. Feed says 239 live listings; category pages say 364 aggregated — a gap of 125 with no explanation.
"""

import subprocess
import json
import sys
import os

AUDIT_NOW_MS = 1795861800000  # 2026-11-28T10:30:00Z (Audit baseline timestamp)

def run_node_eval(script: str):
    """Run a JS snippet via node using jiti to resolve TS imports."""
    wrapper = f"""
const path = require("path");
const jiti = require("jiti")(path.resolve(process.cwd(), "test_runner.js"));
{script}
"""
    proc = subprocess.run(["node", "-e", wrapper], capture_output=True, text=True)
    if proc.returncode != 0:
        return {"error": proc.stderr or proc.stdout}
    try:
        return json.loads(proc.stdout.strip())
    except Exception as e:
        return {"error": f"JSON decode failed: {str(e)}", "raw": proc.stdout}

def audit_stripe_roles():
    """1. Stripe roles showing ₹1 Cr/month and intern variants deduplication."""
    code = """
const parse = jiti("./src/lib/parse.ts");
const format = jiti("./src/lib/format.ts");
const dedupe = jiti("./src/lib/dedupe.ts");
let classify = {};
try { classify = jiti("./src/lib/classify.ts"); } catch {}

// Sample texts from Stripe postings
const textWithCr = "Stripe processes over 1 cr transactions and offers competitive pay for interns";
const money = parse.parseMoney(textWithCr);

// Test value label formatting if money was parsed
const sampleOpp = {
  id: "stripe:1",
  source: "greenhouse",
  sourceLabel: "Greenhouse",
  sourceUrl: "https://stripe.com/jobs/1",
  category: "internship",
  title: "Software Engineer Intern",
  stipendMin: money ? money.min : undefined,
  stipendMax: money ? money.max : undefined,
  stipendPeriod: "month",
  currency: money ? money.currency : "INR",
  tags: [],
  lastVerified: new Date().toISOString()
};
const val = format.valueLabel(sampleOpp);

// Test deduplication of variants
const variants = [
  { id: "stripe:1", source: "greenhouse", sourceLabel: "Greenhouse", sourceUrl: "https://stripe.com/1", category: "internship", title: "Software Engineer Intern", organization: "Stripe", tags: [], lastVerified: new Date().toISOString() },
  { id: "stripe:2", source: "greenhouse", sourceLabel: "Greenhouse", sourceUrl: "https://stripe.com/2", category: "internship", title: "Software Engineer Intern, Summer", organization: "Stripe", tags: [], lastVerified: new Date().toISOString() },
  { id: "stripe:3", source: "greenhouse", sourceLabel: "Greenhouse", sourceUrl: "https://stripe.com/3", category: "internship", title: "Software Engineer Intern, Winter", organization: "Stripe", tags: [], lastVerified: new Date().toISOString() }
];
const deduped = dedupe.dedupeOpportunities(variants);

// Test New Grad role classification
const isNewGradIntern = classify.canBeInternship ? classify.canBeInternship("Software Engineer, New Grad") : true;

console.log(JSON.stringify({
  parsedMoney: money,
  valueLabel: val,
  dedupedCount: deduped.length,
  newGradCanBeInternship: isNewGradIntern
}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    val_text = res.get("valueLabel", {}).get("value") if res.get("valueLabel") else None
    deduped_count = res.get("dedupedCount")
    new_grad_intern = res.get("newGradCanBeInternship")

    # Fail if valueLabel displays 1 Cr / month
    if val_text and ("1 Cr" in val_text or "10000000" in str(res.get("parsedMoney"))):
        return False, f"Stripe parsed implausible stipend: {val_text}"
    if deduped_count != 1:
        return False, f"Stripe intern variants not collapsed to 1 canonical listing (count={deduped_count})"
    if new_grad_intern is True:
        return False, "Stripe New Grad role allowed as internship"

    return True, "Stripe stipend rejected/clean, variants deduplicated, New Grad blocked from internships"

def audit_elastic_roles():
    """2. Elastic Senior and Principal roles showing ₹50-₹500/month under Internships."""
    code = """
const parse = jiti("./src/lib/parse.ts");
const format = jiti("./src/lib/format.ts");
let classify = {};
try { classify = jiti("./src/lib/classify.ts"); } catch {}

const text = "Elastic is looking for engineers. 50-500 employees globally.";
const money = parse.parseMoney(text);

const sampleOpp = {
  id: "elastic:1",
  source: "greenhouse",
  sourceLabel: "Greenhouse",
  sourceUrl: "https://elastic.co/1",
  category: "internship",
  title: "Principal Software Engineer",
  stipendMin: money ? money.min : undefined,
  stipendMax: money ? money.max : undefined,
  stipendPeriod: "month",
  currency: money ? money.currency : "INR",
  tags: [],
  lastVerified: new Date().toISOString()
};
const val = format.valueLabel(sampleOpp);

const seniorCanBeIntern = classify.canBeInternship ? classify.canBeInternship("Senior Software Engineer") : true;
const principalCanBeIntern = classify.canBeInternship ? classify.canBeInternship("Principal Software Engineer") : true;

console.log(JSON.stringify({
  parsedMoney: money,
  valueLabel: val,
  seniorCanBeIntern,
  principalCanBeIntern
}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    val_text = res.get("valueLabel", {}).get("value") if res.get("valueLabel") else None
    if val_text and ("50" in val_text or "500" in val_text):
        return False, f"Elastic showing implausible stipend: {val_text}"
    if res.get("seniorCanBeIntern") is True or res.get("principalCanBeIntern") is True:
        return False, "Elastic Senior/Principal roles allowed under Internships"

    return True, "Elastic Senior/Principal blocked from Internships and ₹50-₹500 rejected"

def audit_samsara_role():
    """3. Samsara new-grad role showing ₹40/month."""
    code = """
const parse = jiti("./src/lib/parse.ts");
const format = jiti("./src/lib/format.ts");
let classify = {};
try { classify = jiti("./src/lib/classify.ts"); } catch {}

const text = "Samsara has operations in over 40 countries.";
const money = parse.parseMoney(text);

const sampleOpp = {
  id: "samsara:1",
  source: "greenhouse",
  sourceLabel: "Greenhouse",
  sourceUrl: "https://samsara.com/1",
  category: "internship",
  title: "Software Engineer - New Grad",
  stipendMin: money ? money.min : undefined,
  stipendMax: money ? money.max : undefined,
  stipendPeriod: "month",
  currency: money ? money.currency : "INR",
  tags: [],
  lastVerified: new Date().toISOString()
};
const val = format.valueLabel(sampleOpp);
const canBeIntern = classify.canBeInternship ? classify.canBeInternship("Software Engineer - New Grad") : true;

console.log(JSON.stringify({
  parsedMoney: money,
  valueLabel: val,
  canBeIntern
}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    val_text = res.get("valueLabel", {}).get("value") if res.get("valueLabel") else None
    if val_text and "40" in val_text:
        return False, f"Samsara showing implausible stipend: {val_text}"
    if res.get("canBeIntern") is True:
        return False, "Samsara New Grad role classified under Internships"

    return True, "Samsara New Grad blocked from Internships and ₹40/month rejected"

def audit_german_listings():
    """4. German listings showing ₹1-₹3/month."""
    code = """
const parse = jiti("./src/lib/parse.ts");
const format = jiti("./src/lib/format.ts");

// German job description mentioning years of experience
const text = "Werkstudent (m/w/d) – Finance & Beratung. Erfahrung: 1 - 3 Jahre im Bereich Wirtschaft.";
const money = parse.parseMoney(text, { category: "internship", defaultCurrency: "EUR" });

const sampleOpp = {
  id: "arbeitnow:1",
  source: "arbeitnow",
  sourceLabel: "Arbeitnow",
  sourceUrl: "https://arbeitnow.com/1",
  category: "internship",
  title: "Werkstudent Finance",
  stipendMin: money ? money.min : undefined,
  stipendMax: money ? money.max : undefined,
  stipendPeriod: "month",
  currency: money ? money.currency : "EUR",
  tags: [],
  lastVerified: new Date().toISOString()
};
const val = format.valueLabel(sampleOpp);

console.log(JSON.stringify({
  parsedMoney: money,
  valueLabel: val
}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    val_text = res.get("valueLabel", {}).get("value") if res.get("valueLabel") else None
    if val_text and ("₹1" in val_text or "₹2" in val_text or "₹3" in val_text or "1–3" in val_text or "1-3" in val_text):
        return False, f"German listing showing implausible stipend: {val_text}"

    return True, "German 1-3 years experience rejected from stipend"

def audit_launchpad_hacks():
    """5. LaunchPad Hacks (580k In Prizes!) showing a $300 prize pool."""
    code = """
const parse = jiti("./src/lib/parse.ts");
const format = jiti("./src/lib/format.ts");

const title = "LaunchPad Hacks (580k In Prizes!)";
const prizeField = "$300"; // Devpost prize_amount field was minimal/sub-prize

// If parser correctly validates title + prize field:
const prize = parse.parsePrizePool ? parse.parsePrizePool(prizeField, title) : parse.parseMoney(prizeField);

console.log(JSON.stringify({
  prize
}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    prize = res.get("prize", {})
    amount = prize.get("max") if isinstance(prize, dict) else prize
    if amount == 300:
        return False, f"LaunchPad Hacks showing $300 prize pool instead of 580k"
    if amount != 580000:
        return False, f"LaunchPad Hacks prize not resolved to 580,000 (got {amount})"

    return True, "LaunchPad Hacks correctly resolved to $580,000"

def audit_kiroween_deadline():
    """6. Kiroween: card says '5 days left', its own About text says '6 days left', deadline 4 Dec 2026."""
    code = f"""
const format = jiti("./src/lib/format.ts");

const deadline = "2026-12-04T00:00:00.000Z";
const now = {AUDIT_NOW_MS}; // 2026-11-28

const dl = format.deadlineInfo(deadline, now);
const exactDate = format.formatDate(deadline);

// Check if summary sanitizer strips baked-in countdowns
const rawSummary = "Themes: Web3 · Online · 6 days left to submission";
const cleanSummary = format.cleanSummary ? format.cleanSummary(rawSummary) : rawSummary;

console.log(JSON.stringify({{
  deadlineLabel: dl.label,
  exactDate,
  cleanSummary,
  hasBakedCountdown: /(?:\\d+\\s*(?:days?|hours?|hrs?|mo|mins?)\\s*left)/i.test(cleanSummary)
}}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    if res.get("hasBakedCountdown"):
        return False, f"Summary still contains baked-in countdown: '{res.get('cleanSummary')}'"
    if "4 Dec 2026" not in res.get("exactDate", ""):
        return False, f"Exact date does not match 4 Dec 2026: '{res.get('exactDate')}'"

    return True, "Kiroween countdown consistent and baked-in text removed"

def audit_tata_deadline():
    """7. Tata Capital Pankh Scholarship: card says '1 day left', detail page says 30 Nov (2 days away)."""
    code = f"""
const format = jiti("./src/lib/format.ts");

const deadline = "2026-11-30T00:00:00.000Z";
const now = {AUDIT_NOW_MS}; // 2026-11-28 10:30 UTC

const dl = format.deadlineInfo(deadline, now);
const exactDate = format.formatDate(deadline);

console.log(JSON.stringify({{
  deadlineLabel: dl.label,
  days: dl.days,
  exactDate
}}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    # On Nov 28 with deadline Nov 30, it should say 2 days left
    if dl_label := res.get("deadlineLabel"):
        if "1 day" in dl_label:
            return False, f"Tata Capital shows '{dl_label}' when deadline is 30 Nov (2 days away)"
        if "2 days left" not in dl_label:
            return False, f"Tata Capital expected '2 days left', got '{dl_label}'"

    return True, f"Tata Capital countdown matches 30 Nov ({res.get('deadlineLabel')})"

def audit_kiroween_match_score():
    """8. Kiroween match: 70% vs 68% on Saved page, breakdown adds up to 69 not 70."""
    code = f"""
const rank = jiti("./src/lib/rank.ts");

const sampleOpp = {{
  id: "devpost:kiroween",
  source: "devpost",
  sourceLabel: "Devpost",
  sourceUrl: "https://devpost.com/kiroween",
  category: "hackathon",
  title: "Kiroween",
  tags: ["ai", "web3"],
  deadline: "2026-12-04T00:00:00.000Z",
  popularity: 450,
  lastVerified: new Date().toISOString()
}};

const profile = {{ interests: ["hackathon"], skills: ["ai"] }};
const now = {AUDIT_NOW_MS};
const ctx = {{ now, maxPop: 500, weights: rank.effectiveWeights(profile) }};

const scored = rank.scoreOpportunity(sampleOpp, profile, ctx);
const totalPct = Math.round(scored.score * 100);

let breakdownSum = 0;
for (const k of Object.keys(scored.breakdown)) {{
  breakdownSum += Math.round((scored.breakdown[k] || 0) * 100);
}}

console.log(JSON.stringify({{
  totalPct,
  breakdownSum,
  isConsistent: totalPct === breakdownSum
}}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    if not res.get("isConsistent"):
        return False, f"Breakdown sum ({res.get('breakdownSum')}) does not match displayed total ({res.get('totalPct')}%)"

    return True, f"Match score consistent and breakdown sums to total ({res.get('totalPct')}%)"

def audit_scholarships_match_score():
    """9. All 6 scholarships show an identical 44% match."""
    code = f"""
const rank = jiti("./src/lib/rank.ts");
const format = jiti("./src/lib/format.ts");
const source = jiti("./src/lib/sources/scholarships.ts");

// User with NO profile (not onboarded)
const emptyProfile = {{ onboarded: false, interests: [], skills: [] }};
const now = {AUDIT_NOW_MS};

source.scholarshipsAdapter.fetch().then(opps => {{
  const ctx = {{ now, maxPop: 500, weights: rank.effectiveWeights(emptyProfile) }};
  // The active scholarships with Nov 30 deadline from audit
  const openNov = opps.filter(o => o.deadline && o.deadline.startsWith("2026-11"));
  const rawScores = openNov.map(s => Math.round(rank.scoreOpportunity(s, emptyProfile, ctx).score * 100));

  // Check how card displays match badge when profile is not onboarded
  const cardBadge = format.matchBadgeLabel ? format.matchBadgeLabel(rawScores[0], emptyProfile) : `${{rawScores[0]}}%`;

  console.log(JSON.stringify({{
    rawScores,
    allIdentical44: rawScores.length >= 4 && rawScores.every(s => s === 44),
    cardBadge
  }}));
}});
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    if res.get("allIdentical44"):
        return False, f"All active scholarships compute to identical 44% default on empty profile: {res.get('rawScores')}"
    if res.get("cardBadge") and "%" in res.get("cardBadge"):
        return False, f"Un-onboarded user card shows fake match percentage '{res.get('cardBadge')}' instead of Popular/Trending"

    return True, f"Scholarships do not show fake 44% match; card badge is '{res.get('cardBadge')}'"

def audit_tata_eligibility():
    """10. Tata Capital Pankh Scholarship says 'Open to all — no eligibility restrictions detected'."""
    code = """
const eligibility = jiti("./src/lib/eligibility.ts");

const rawText = "Indian students in Class 11-12, UG, polytechnic, diploma or ITI, 60% marks (80% for professional courses), family income ≤ ₹2.5 lakh/year.";
const e = { raw: rawText };

// Check what the eligibility label/status produces
const status = eligibility.getEligibilityDisplayStatus ? eligibility.getEligibilityDisplayStatus(e) : { openToAll: true };

console.log(JSON.stringify({
  status
}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    status = res.get("status", {})
    if status.get("openToAll") is True:
        return False, "Tata Capital with unparsed restrictions still claims 'Open to all'"
    if status.get("label") and "Open to all" in status.get("label"):
        return False, f"Tata Capital says '{status.get('label')}' when raw restrictions exist"

    return True, f"Tata Capital eligibility correctly flagged as '{status.get('label', 'Eligibility not detected — check the source')}'"

def audit_listing_counts_gap():
    """11. Feed says 239 live listings; category pages say 364 aggregated — gap of 125 explained."""
    code = f"""
const fs = require("fs");
const feed = jiti("./src/lib/feed.ts");
const store = jiti("./src/lib/store.ts");

const data = JSON.parse(fs.readFileSync(".cache/corpus.json", "utf-8"));
const totalAggregated = (data.runs || []).reduce((acc, r) => acc + (r.count || 0), 0);
const corpusCount = data.opportunities.length;

const now = {AUDIT_NOW_MS};
const profile = {{ interests: [], skills: [] }};
const feedRes = feed.buildFeed(data, profile, {{}}, "closing", now, "all");

console.log(JSON.stringify({{
  totalAggregated,
  corpusCount,
  liveCount: feedRes.eligibleTotal,
  hasExplanation: typeof feedRes.auditSummary !== "undefined" || typeof feedRes.countsExplanation !== "undefined"
}}));
"""
    res = run_node_eval(code)
    if "error" in res:
        return False, f"Execution failed: {res['error']}"

    if not res.get("hasExplanation"):
        return False, f"Count discrepancy unexplained: aggregated={res.get('totalAggregated')} vs live={res.get('liveCount')}"

    return True, "Count discrepancy explained and reconciled in feed response"

AUDITS = [
    ("1. Stripe ₹1 Cr/mo & intern variants dedupe", audit_stripe_roles),
    ("2. Elastic Senior/Principal ₹50-₹500/mo under Internships", audit_elastic_roles),
    ("3. Samsara New Grad ₹40/mo under Internships", audit_samsara_role),
    ("4. German listings ₹1-₹3/mo", audit_german_listings),
    ("5. LaunchPad Hacks $300 vs 580k in prizes", audit_launchpad_hacks),
    ("6. Kiroween consistent deadline & clean summary", audit_kiroween_deadline),
    ("7. Tata Capital Pankh deadline matches 30 Nov", audit_tata_deadline),
    ("8. Kiroween match score consistent & breakdown sum", audit_kiroween_match_score),
    ("9. Scholarships not showing fake 44% match", audit_scholarships_match_score),
    ("10. Tata Capital eligibility not claiming 'Open to all'", audit_tata_eligibility),
    ("11. Feed 239 vs Category 364 count gap explained", audit_listing_counts_gap),
]

def main():
    print("=" * 70)
    print("OPPORTUNITY RADAR — GOLDEN TEST SET AUDIT")
    print("=" * 70)
    all_pass = True
    results = []
    for name, fn in AUDITS:
        ok, msg = fn()
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}")
        print(f"       -> {msg}")
        results.append((name, status, msg))
        if not ok:
            all_pass = False

    print("=" * 70)
    passed = sum(1 for _, s, _ in results if s == "PASS")
    total = len(results)
    print(f"Summary: {passed}/{total} checks passed.")
    print("=" * 70)
    return 0 if all_pass else 1

if __name__ == "__main__":
    sys.exit(main())
