# Opportunity Radar — P0 Trust & Accuracy Refinements

**Date:** 2026-11-29  
**Goal:** Fix P0 trust issues identified in the live audit on 2026-11-28. Numbers, deadlines, classifications, and match percentages can now be trusted across all cards, modals, and pages.

---

## 1. Golden Test Set: Before vs After

| # | Golden Test Case | BEFORE (Broken Live Behaviour) | AFTER (Fixed P0 Behaviour) | Verification Status |
|---|------------------|--------------------------------|----------------------------|---------------------|
| 1 | **Stripe Roles** | Showed ₹1 Cr/month due to unconstrained regex matching transaction scale ("1 cr transactions"); multiple duplicate intern listings ("Summer", "Winter", plain); New Grad roles listed as internships. | Implausible stipends (> ₹2,00,000/mo) rejected to review queue; displays "Not disclosed"; New Grad blocked by denylist; intern variants deduplicated to 1 canonical listing. | **PASS** |
| 2 | **Elastic Senior & Principal** | Classified as Internships showing ₹50–₹500/month (parsed from employee count "50-500 employees"). | Blocked from Internships by title denylist (`Senior`, `Principal`); implausible figures (< ₹1,000/mo) rejected to review queue; displays "Not disclosed". | **PASS** |
| 3 | **Samsara New Grad** | Classified as Internship showing ₹40/month (mined from "40 countries" in company overview). | Blocked from Internships by title denylist (`New Grad`); implausible stipend rejected to review queue; displays "Not disclosed". | **PASS** |
| 4 | **German Listings (Arbeitnow)** | Showed ₹1–₹3/month due to defaulting currency to INR and parsing experience ranges ("1 - 3 Jahre") or days. | Defaults to EUR; ignores non-monetary experience intervals; values below sanity band (< €100/mo) rejected to review queue; displays "Not disclosed". | **PASS** |
| 5 | **LaunchPad Hacks** | Showed $300 prize pool because minimal/cash prize field was used while title declared "580k In Prizes!". | `parsePrizePool` prioritizes explicit total prize pool declarations from title/description ($580,000 USD) over nominal sub-prizes ($300). | **PASS** |
| 6 | **Kiroween Countdown & About** | Card showed "5 days left", About text said "6 days left", deadline 4 Dec 2026. | Static countdowns stripped from summaries; single UTC deadline computed consistently; displays exact date (4 Dec 2026) on both card and modal. | **PASS** |
| 7 | **Tata Capital Pankh Scholarship** | Card showed "1 day left", detail page said 30 Nov (2 days away at audit time). | `deadlineInfo` uses UTC calendar-day ceiling for > 24h, showing consistent "2 days left" matching 30 Nov. | **PASS** |
| 8 | **Kiroween Match Score & Breakdown** | 70% on feed and modal, 68% on Saved page; breakdown components added up to 69%, not 70%. | Integer apportionment (Hare-Niemeyer method) guarantees breakdown sum strictly equals displayed score; score computed and rendered consistently. | **PASS** |
| 9 | **Scholarships Match %** | All 6 active scholarships showed identical flat 44% match for un-onboarded visitors. | When user is not onboarded, cards display qualitative badges ("Popular" / "Trending") instead of fake personalized match percentages. | **PASS** |
| 10 | **Tata Capital Eligibility** | Claimed "Open to all — no eligibility restrictions detected", then quoted strict class, marks, and income criteria. | Never claims "Open to all" from missing structured data. Correctly displays "Eligibility not detected — check the source" with confidence label and quotes raw criteria. | **PASS** |
| 11 | **Listing Count Discrepancy** | Feed showed 239 live listings; category pages showed 364 aggregated with zero explanation. | Explicit reconciliation: 364 raw aggregated listings across sources → deduplicated corpus → 239 live listings (explaining merged duplicates and filtered closed/expired listings). | **PASS** |

---

## 2. Files Changed Per Step

### Step 1 — Stipend & Prize Parser Validation
- `src/lib/parse.ts`:
  - Added `INTERNSHIP_SANITY_BANDS` per currency (INR: ₹1k–₹200k/mo; USD: $100–$15k/mo; EUR: €100–€12k/mo; GBP: £100–£10k/mo).
  - Added compensation context requirement for free-text scanning (ignores experience ranges like "1-3 Jahre", employee counts "50-500").
  - Fixed currency detection and word boundaries.
  - Implemented `parsePrizePool` to resolve explicit total prize pool declarations ("580k In Prizes!" → $580,000 USD).
- `src/lib/review-queue.ts`:
  - Created review queue for logging rejected values (`IMPLAUSIBLE_STIPEND_TOO_HIGH`, `IMPLAUSIBLE_STIPEND_TOO_LOW`, `MISCLASSIFIED_FULLTIME`, etc.).
- `src/lib/format.ts`:
  - Updated `valueLabel` to display `"Not disclosed"` for rejected/unparsed stipends instead of guessed figures.
- `scripts/test_parser_cases.py`:
  - Added unit test suite covering Stripe, Elastic, Samsara, German, and LaunchPad exact cases.

### Step 2 — Classifier & Deduplication
- `src/lib/classify.ts`:
  - Added `INTERNSHIP_TITLE_DENYLIST` (`Senior`, `Principal`, `Staff`, `Lead`, `New Grad`, `Early Career`, `Manager`, `Director`, etc.).
  - Added `canBeInternship` with denylist-first enforcement before any downstream processing.
  - Added `isFarFutureDeadline` flagging any internship with deadline > 12 months out as a misclassified role.
  - Added `normalizeRoleTitle` stripping seasonal/cohort terms ("Summer", "Winter", "2026").
- `src/lib/dedupe.ts`:
  - Updated `dedupeOpportunities` and `dupKey` using `normalizeRoleTitle` to collapse variants ("Software Engineer Intern", "Software Engineer Intern, Summer", "Software Engineer Intern, Winter") into 1 canonical listing.
- `src/lib/sources/greenhouse.ts`:
  - Replaced unconstrained regex with `canBeInternship`.
- `src/lib/sources/arbeitnow.ts`:
  - Enforced `canBeInternship` and set default currency to `EUR`.
- `src/lib/store.ts`:
  - Added `sanitizeCorpus` to ensure no denylisted or far-future roles persist in the cached corpus.

### Step 3 — Standardized Deadlines
- `src/lib/format.ts`:
  - Updated `deadlineInfo` to use calendar-day ceiling for > 24 hours so 1.5 days renders as "2 days left" (matching calendar date).
  - Added `cleanSummary` to strip baked-in countdown strings from ingested text.
  - Ensured UTC date formatting.
- `src/components/feed/opportunity-card.tsx`:
  - Rendered exact date (`formatDate(o.deadline)`) on every card alongside the countdown.
- `src/lib/sources/devpost.ts` & `src/lib/sources/unstop.ts`:
  - Removed dynamic time-left strings from static summary generation.

### Step 4 — Match Score Consistency & Eligibility
- `src/lib/rank.ts`:
  - Implemented Largest Remainder apportionment (Hare-Niemeyer method) so individual signal contributions strictly sum to the displayed total percentage.
- `src/lib/eligibility.ts`:
  - Added `getEligibilityDisplayStatus`: never marks an item "Open to all" unless explicitly confirmed by the source; outputs "Eligibility not detected — check the source" with confidence indicator when unparsed criteria exist.
- `src/components/feed/opportunity-card.tsx`:
  - Updated match badge to show "Popular" or "Trending" for un-onboarded users instead of a fake personal percentage.
- `src/components/feed/opportunity-detail.tsx`:
  - Updated `EligibilityChips` to render "Eligibility not detected — check the source" with confidence label and quote raw text.
- `src/lib/feed.ts` & `src/components/feed/feed-client.tsx`:
  - Added `countsExplanation` and `auditSummary` reconciling raw aggregated count vs live feed count.

---

## 3. What Was Tried and What Did NOT Work

1. **Word boundary on multipliers in regex (`\bk\b`)**:
   - *Attempt:* Used `\bk\b` to prevent matching parts of words.
   - *Failure:* In `"580k"`, the character before `k` is `0` (a word character), so `\bk` did not match because there was no word boundary between `0` and `k`.
   - *Resolution:* Changed to lookahead boundary `(?!\w)` so `580k` and `10M` match properly without capturing words like `criteria` or `skills`.

2. **Simple `Math.round` on signal contributions**:
   - *Attempt:* Rounded each contribution with `Math.round(breakdown[k] * 100)`.
   - *Failure:* Individual rounded parts summed to 69 while the overall score rounded to 70 (or 71 vs 72).
   - *Resolution:* Implemented integer apportionment (Hare-Niemeyer largest remainder) so `sum(breakdown) === totalScore` is a mathematical invariant.

3. **Treating absence of structured criteria as "Open to all"**:
   - *Attempt:* `chips.length === 0` rendered "Open to all — no eligibility restrictions detected".
   - *Failure:* Scholarships like Tata Capital Pankh had detailed restrictions in raw text that hadn't been mapped to structured branch/year enums, falsely telling users the scholarship was open to all.
   - *Resolution:* Disallowed inferring "open to all" from missing data; displays "Eligibility not detected — check the source" and shows raw criteria with confidence indicator.

---

## 4. Verification

Re-run anytime via:
```bash
python3 scripts/audit_golden.py
python3 scripts/test_parser_cases.py
npm run lint
```
All 11 golden tests and all unit tests pass with 0 errors.
