#!/usr/bin/env python3
"""
scripts/test_parser_cases.py — Unit tests for Step 1 exact broken cases:
- Stripe ₹1 Cr/month: rejected as implausible (> ₹2,00,000/mo) / not disclosed
- Elastic ₹50-₹500/month: rejected as implausible (< ₹1,000/mo) / not disclosed
- Samsara ₹40/month: rejected as implausible (< ₹1,000/mo) / not disclosed
- German ₹1-₹3/month: rejected as implausible (< €100/mo or non-monetary experience text)
- LaunchPad $300 vs 580k: resolved to 580,000 USD total prize pool
"""

import subprocess
import json
import sys

def run_test():
    script = """
const path = require("path");
const jiti = require("jiti")(path.resolve(process.cwd(), "test_runner.js"));
const parse = jiti("./src/lib/parse.ts");
const format = jiti("./src/lib/format.ts");

const results = [];

// Case 1: Stripe ₹1 Cr/month
const stripeMoney = parse.parseMoney("Stripe processes over 1 cr transactions and offers competitive pay for interns", {
  category: "internship",
  defaultCurrency: "INR",
  isJobDescription: true
});
const stripeOpp = {
  id: "stripe:1",
  source: "greenhouse",
  sourceLabel: "Greenhouse",
  sourceUrl: "https://stripe.com/1",
  category: "internship",
  title: "Software Engineer Intern",
  stipendMin: stripeMoney?.min,
  stipendMax: stripeMoney?.max,
  stipendPeriod: "month",
  currency: "INR",
  tags: [],
  lastVerified: new Date().toISOString()
};
const stripeVal = format.valueLabel(stripeOpp);
results.push({
  name: "Stripe ₹1 Cr/month",
  expectedRejected: true,
  gotMoney: stripeMoney,
  cardValue: stripeVal?.value,
  pass: stripeMoney === undefined && stripeVal?.value === "Not disclosed"
});

// Case 2: Elastic ₹50-₹500/month
const elasticMoney = parse.parseMoney("Elastic has 50-500 employees globally.", {
  category: "internship",
  defaultCurrency: "INR",
  isJobDescription: true
});
const elasticOpp = {
  id: "elastic:1",
  source: "greenhouse",
  sourceLabel: "Greenhouse",
  sourceUrl: "https://elastic.co/1",
  category: "internship",
  title: "Principal Software Engineer",
  stipendMin: elasticMoney?.min,
  stipendMax: elasticMoney?.max,
  stipendPeriod: "month",
  currency: "INR",
  tags: [],
  lastVerified: new Date().toISOString()
};
const elasticVal = format.valueLabel(elasticOpp);
results.push({
  name: "Elastic ₹50-₹500/month",
  expectedRejected: true,
  gotMoney: elasticMoney,
  cardValue: elasticVal?.value,
  pass: elasticMoney === undefined && elasticVal?.value === "Not disclosed"
});

// Case 3: Samsara ₹40/month
const samsaraMoney = parse.parseMoney("Samsara has operations in over 40 countries.", {
  category: "internship",
  defaultCurrency: "INR",
  isJobDescription: true
});
const samsaraOpp = {
  id: "samsara:1",
  source: "greenhouse",
  sourceLabel: "Greenhouse",
  sourceUrl: "https://samsara.com/1",
  category: "internship",
  title: "Software Engineer - New Grad",
  stipendMin: samsaraMoney?.min,
  stipendMax: samsaraMoney?.max,
  stipendPeriod: "month",
  currency: "INR",
  tags: [],
  lastVerified: new Date().toISOString()
};
const samsaraVal = format.valueLabel(samsaraOpp);
results.push({
  name: "Samsara ₹40/month",
  expectedRejected: true,
  gotMoney: samsaraMoney,
  cardValue: samsaraVal?.value,
  pass: samsaraMoney === undefined && samsaraVal?.value === "Not disclosed"
});

// Case 4: German ₹1-₹3/month
const germanMoney = parse.parseMoney("Werkstudent (m/w/d) – Finance & Beratung. Erfahrung: 1 - 3 Jahre im Bereich Wirtschaft.", {
  category: "internship",
  defaultCurrency: "EUR",
  isJobDescription: true
});
const germanOpp = {
  id: "arbeitnow:1",
  source: "arbeitnow",
  sourceLabel: "Arbeitnow",
  sourceUrl: "https://arbeitnow.com/1",
  category: "internship",
  title: "Werkstudent Finance",
  stipendMin: germanMoney?.min,
  stipendMax: germanMoney?.max,
  stipendPeriod: "month",
  currency: "EUR",
  tags: [],
  lastVerified: new Date().toISOString()
};
const germanVal = format.valueLabel(germanOpp);
results.push({
  name: "German ₹1-₹3/month",
  expectedRejected: true,
  gotMoney: germanMoney,
  cardValue: germanVal?.value,
  pass: germanMoney === undefined && germanVal?.value === "Not disclosed"
});

// Case 5: LaunchPad Hacks $300 vs 580k in prizes
const launchpadPrize = parse.parsePrizePool("$300", "LaunchPad Hacks (580k In Prizes!)", "USD");
const launchpadOpp = {
  id: "devpost:launchpad",
  source: "devpost",
  sourceLabel: "Devpost",
  sourceUrl: "https://devpost.com/launchpad",
  category: "hackathon",
  title: "LaunchPad Hacks (580k In Prizes!)",
  prizeAmount: launchpadPrize?.max,
  currency: launchpadPrize?.currency ?? "USD",
  tags: [],
  lastVerified: new Date().toISOString()
};
const launchpadVal = format.valueLabel(launchpadOpp);
results.push({
  name: "LaunchPad $300 vs 580k in prizes",
  expectedAmount: 580000,
  gotAmount: launchpadPrize?.max,
  cardValue: launchpadVal?.value,
  pass: launchpadPrize?.max === 580000 && launchpadVal?.value === "$580,000"
});

console.log(JSON.stringify(results));
"""
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    if proc.returncode != 0:
        print("Execution failed:", proc.stderr or proc.stdout)
        return 1

    results = json.loads(proc.stdout.strip())
    print("=" * 60)
    print("PARSER EXACT BROKEN CASES UNIT TESTS")
    print("=" * 60)
    all_ok = True
    for r in results:
        status = "PASS" if r["pass"] else "FAIL"
        print(f"[{status}] {r['name']}")
        print(f"       -> Card value: '{r['cardValue']}', raw money: {r.get('gotMoney') or r.get('gotAmount')}")
        if not r["pass"]:
            all_ok = False
    print("=" * 60)
    print("Summary:", "ALL PASSED" if all_ok else "SOME FAILED")
    print("=" * 60)
    return 0 if all_ok else 1

if __name__ == "__main__":
    sys.exit(run_test())
