import * as chrono from "chrono-node";
import { addToReviewQueue } from "./review-queue";
import type { StipendPeriod } from "./types";

/**
 * Coerce many date representations into an ISO string (or undefined).
 * Accepts: Date, epoch seconds, epoch ms, ISO/loose strings.
 */
export function toISO(value: unknown): string | undefined {
  if (value == null) return undefined;
  if (value instanceof Date) return isNaN(+value) ? undefined : value.toISOString();
  if (typeof value === "number") {
    // Heuristic: < 1e12 → seconds, else ms.
    const ms = value < 1e12 ? value * 1000 : value;
    const d = new Date(ms);
    return isNaN(+d) ? undefined : d.toISOString();
  }
  if (typeof value === "string") {
    const trimmed = value.trim();
    if (!trimmed) return undefined;
    const direct = new Date(trimmed);
    if (!isNaN(+direct) && /\d{4}/.test(trimmed)) return direct.toISOString();
    // Fall back to natural-language parsing.
    const parsed = chrono.parseDate(trimmed, new Date());
    return parsed ? parsed.toISOString() : undefined;
  }
  return undefined;
}

/**
 * Parse a human date *range* like "May 19 - Aug 17, 2026" and return the END
 * (the close date that matters for deadlines). Falls back to the single date.
 */
export function parseRangeEnd(text: string | undefined): string | undefined {
  if (!text) return undefined;
  const results = chrono.parse(text, new Date(), { forwardDate: true });
  if (!results.length) return undefined;
  const last = results[results.length - 1];
  const end = last.end ?? last.start;
  const d = end.date();
  return isNaN(+d) ? undefined : d.toISOString();
}

export function parseRangeStart(text: string | undefined): string | undefined {
  if (!text) return undefined;
  const results = chrono.parse(text, new Date(), { forwardDate: true });
  if (!results.length) return undefined;
  const d = results[0].start.date();
  return isNaN(+d) ? undefined : d.toISOString();
}

export interface MoneyParse {
  min?: number;
  max?: number;
  currency: string;
  period?: StipendPeriod;
  isPlausible?: boolean;
}

const CURRENCY_HINTS: [RegExp, string][] = [
  [/₹|rs\.?|\binr\b|rupees?/i, "INR"],
  [/\$|\busd\b|dollars?/i, "USD"],
  [/€|\beur\b|euros?/i, "EUR"],
  [/£|\bgbp\b|pounds?/i, "GBP"],
];

/**
 * Plausible sanity bands for monthly internship stipends by currency.
 * An internship under ₹1,000/mo or over ₹2,00,000/mo is implausible.
 * Applied per currency (not converting € into a ₹ band).
 */
export const INTERNSHIP_SANITY_BANDS: Record<string, { min: number; max: number }> = {
  INR: { min: 1_000, max: 200_000 },
  USD: { min: 100, max: 15_000 },
  EUR: { min: 100, max: 12_000 },
  GBP: { min: 100, max: 10_000 },
};

export function detectPeriod(text: string | undefined): StipendPeriod {
  if (!text) return "month";
  const l = text.toLowerCase();
  if (/\b(?:year|annum|p\.?a\.?|annual|per annum)\b/i.test(l)) return "year";
  if (/\b(?:week|weekly|per week|\/wk)\b/i.test(l)) return "week";
  if (/\b(?:month|p\.?m\.?|\/mo|monthly|per month|pro monat)\b/i.test(l)) return "month";
  if (/\b(?:one-time|lump sum|total|fixed)\b/i.test(l)) return "one-time";
  return "month";
}

export interface ParseMoneyOptions {
  category?: string;
  defaultCurrency?: string;
  title?: string;
  organization?: string;
  source?: string;
  isJobDescription?: boolean;
}

/**
 * Helper to normalize numbers with multipliers like k, m, lakh, crore.
 */
function extractNumbersWithMultipliers(text: string): { value: number; raw: string }[] {
  const nums: { value: number; raw: string }[] = [];
  const re = /(?:^|[^\w.])([\d,]+(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|cr|k|thousand|million|m)?(?!\w)/gi;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    let n = parseFloat(m[1].replace(/,/g, ""));
    if (isNaN(n)) continue;
    const unit = (m[2] || "").toLowerCase();
    if (/lakh|lac/.test(unit)) n *= 100_000;
    else if (/crore|cr/.test(unit)) n *= 10_000_000;
    else if (unit === "k" || unit === "thousand") n *= 1_000;
    else if (unit === "m" || unit === "million") n *= 1_000_000;
    if (n > 0) nums.push({ value: n, raw: m[0].trim() });
  }
  return nums;
}

/**
 * Parse messy money strings: "Rs 10,000-15,000/month", "$50,000 in prizes",
 * "₹2 Lakh", "Unpaid". Returns min/max + detected currency + period.
 *
 * Implements Step 1 validation:
 * - Parses currency, amount and period separately.
 * - Rejects implausible internship values (< ₹1,000/mo or > ₹2,00,000/mo, or currency equivalent).
 * - Avoids falsely extracting numbers from experience (1 - 3 Jahre) or employee count (50-500).
 */
export function parseMoney(
  text: string | undefined,
  opts?: ParseMoneyOptions,
): MoneyParse | undefined {
  if (!text) return undefined;
  const lower = text.toLowerCase();

  if (/\b(?:unpaid|no stipend|not disclosed|volunteer)\b/i.test(lower)) {
    return { min: 0, max: 0, currency: opts?.defaultCurrency ?? "INR", period: "month", isPlausible: true };
  }

  // Detect currency
  let currency = opts?.defaultCurrency ?? "INR";
  for (const [re, cur] of CURRENCY_HINTS) {
    if (re.test(text)) {
      currency = cur;
      break;
    }
  }

  const period = detectPeriod(text);

  // If scanning a free-form job description (like Greenhouse or Arbeitnow),
  // we must be extra conservative: avoid matching experience (1-3 Jahre), employee counts (50-500 employees), etc.
  const isFreeText = (opts?.isJobDescription ?? false) || text.length > 80;
  if (isFreeText) {
    // Look specifically for compensation context sentences/clauses
    const compMatch = text.match(
      /(?:stipend|salary|compensation|pay|remuneration|gehalt|vergütung|stundenlohn|hourly rate|monthly pay|wage)[^.\n;]{0,80}/i,
    );
    const currencyMatch = text.match(
      /(?:₹|\$|€|£|inr|usd|eur|gbp)\s*[\d,]+(?:\.\d+)?(?:\s*(?:k|lakh|thousand|million|crore))?(?:\s*[-–]\s*[\d,]+(?:\.\d+)?)?(?:\s*(?:\/|\bper\b)\s*(?:mo|month|hr|hour|yr|year|week|monat))?/i,
    );

    if (!compMatch && !currencyMatch) {
      // No compensation indicators in text
      return undefined;
    }

    // Filter text to relevant compensation context
    const contextSnippet = [compMatch?.[0], currencyMatch?.[0]].filter(Boolean).join(" ");
    return validateAndNormalizeMoney(contextSnippet, currency, period, opts);
  }

  return validateAndNormalizeMoney(text, currency, period, opts);
}

function validateAndNormalizeMoney(
  text: string,
  currency: string,
  period: StipendPeriod,
  opts?: ParseMoneyOptions,
): MoneyParse | undefined {
  // Filter out experience indicators: e.g. "1 - 3 Jahre", "1-3 years"
  const sanitizedText = text.replace(/[\d,]+(?:\.\d+)?\s*[-–]\s*[\d,]+(?:\.\d+)?\s*(?:jahre|years?|yrs?|months?|monate|tage|days?)\b/gi, " ");

  const nums = extractNumbersWithMultipliers(sanitizedText);
  if (!nums.length) return undefined;

  const values = nums.map((n) => n.value).sort((a, b) => a - b);
  const min = values[0];
  const max = values[values.length - 1];

  // Convert to monthly equivalent for internship sanity checks
  let monthlyMin = min;
  let monthlyMax = max;
  if (period === "year") {
    monthlyMin = min / 12;
    monthlyMax = max / 12;
  } else if (period === "week") {
    monthlyMin = min * 4;
    monthlyMax = max * 4;
  }

  // If this is an internship (default assumption for stipend check)
  const isInternship = opts?.category === "internship" || !opts?.category;
  if (isInternship) {
    const band = INTERNSHIP_SANITY_BANDS[currency] ?? INTERNSHIP_SANITY_BANDS.INR;

    // Check sanity band
    if (monthlyMax > band.max || monthlyMin < band.min) {
      // If no explicit currency was found and value is ridiculously small (like 1-3),
      // it was likely non-monetary text like "1-3 years experience" or "50-500 employees"
      addToReviewQueue({
        source: opts?.source ?? "ingest",
        title: opts?.title ?? "Unknown Listing",
        organization: opts?.organization,
        category: "internship",
        reason: monthlyMax > band.max ? "IMPLAUSIBLE_STIPEND_TOO_HIGH" : "IMPLAUSIBLE_STIPEND_TOO_LOW",
        rawValue: text.slice(0, 100),
        detectedValue: { min, max, currency, period, monthlyMin, monthlyMax },
      });
      return undefined;
    }
  }

  return { min, max, currency, period, isPlausible: true };
}

/**
 * Prize pool parser for hackathons and competitions.
 * Correctly extracts explicit total prize pool from title or text,
 * resolving cases like "LaunchPad Hacks (580k In Prizes!)" where a sub-prize might be $300.
 */
export function parsePrizePool(
  prizeField: string | undefined,
  titleOrText?: string,
  defaultCurrency = "USD",
): MoneyParse | undefined {
  let currency = defaultCurrency;
  let explicitAmount: number | undefined;

  // 1. Check title/description for explicit prize pool declarations
  // e.g. "LaunchPad Hacks (580k In Prizes!)", "Pool of $50,000", "580k in prizes"
  const candidates: string[] = [];
  if (titleOrText) candidates.push(titleOrText);
  if (prizeField) candidates.push(prizeField);

  for (const hay of candidates) {
    for (const [re, cur] of CURRENCY_HINTS) {
      if (re.test(hay)) {
        currency = cur;
        break;
      }
    }

    const prizeMatch = hay.match(
      /(?:(?:pool of|\$|usd|in)\s*)?([\d,.]+\s*(?:k|thousand|m|million|lakh|lac|crore|cr)?)\s*(?:in prizes?|prize pool|total prizes?)/i,
    );
    if (prizeMatch) {
      const extracted = extractNumbersWithMultipliers(prizeMatch[1]);
      if (extracted.length > 0 && extracted[0].value > 0) {
        explicitAmount = extracted[0].value;
        break;
      }
    }
  }

  // 2. Parse prizeField if present
  let fieldAmount: number | undefined;
  if (prizeField) {
    const fieldNums = extractNumbersWithMultipliers(prizeField);
    if (fieldNums.length > 0) {
      fieldAmount = fieldNums[fieldNums.length - 1].value;
    }
  }

  // Determine final prize amount: explicit total prize pool declaration wins if larger
  let finalAmount = explicitAmount ?? fieldAmount;
  if (explicitAmount && fieldAmount && explicitAmount > fieldAmount) {
    finalAmount = explicitAmount;
  }

  if (finalAmount == null || finalAmount <= 0) return undefined;

  return {
    min: finalAmount,
    max: finalAmount,
    currency,
    period: "one-time",
    isPlausible: true,
  };
}
