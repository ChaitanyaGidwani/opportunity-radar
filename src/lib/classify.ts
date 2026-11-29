import { addToReviewQueue } from "./review-queue";

/**
 * Title denylist: Roles that can NEVER be internships unless explicitly
 * tagged as an internship by the primary source.
 * The denylist runs first before any LLM / Groq call and wins.
 */
export const INTERNSHIP_TITLE_DENYLIST: RegExp[] = [
  /\bsenior\b/i,
  /\bprincipal\b/i,
  /\bstaff\b/i,
  /\blead\b/i,
  /\bnew[- ]?grad(?:uate)?\b/i,
  /\bearly[- ]?career\b/i,
  /\bmanager\b/i,
  /\bdirector\b/i,
  /\bhead of\b/i,
  /\bvp\b/i,
  /\barchitect\b/i,
  /\bfull[- ]?time\b/i,
  /\bexperienced\b/i,
  /\bmid[- ]?level\b/i,
];

const MS_YEAR = 365.25 * 86_400_000;

/**
 * Checks if a deadline is more than 12 months out from now.
 * An internship with a deadline > 12 months out is almost always
 * a misclassified full-time role or evergreen placeholder.
 */
export function isFarFutureDeadline(deadline: string | undefined, now = Date.now()): boolean {
  if (!deadline) return false;
  const t = new Date(deadline).getTime();
  if (isNaN(t)) return false;
  return t - now > MS_YEAR;
}

export interface ClassificationOptions {
  explicitlyTagged?: boolean;
  deadline?: string;
  now?: number;
  source?: string;
  organization?: string;
}

/**
 * Determines whether a job listing can legitimately be classified as an internship.
 * 1. Denylist check runs first and wins.
 * 2. Far-future deadline check (> 12 months out) flags and drops to review queue.
 */
export function canBeInternship(title: string, opts?: ClassificationOptions): boolean {
  if (!title) return false;
  const trimmed = title.trim();

  // Denylist check: Senior, Principal, Staff, Lead, New Grad, Early Career, etc.
  for (const re of INTERNSHIP_TITLE_DENYLIST) {
    if (re.test(trimmed)) {
      if (!opts?.explicitlyTagged) {
        addToReviewQueue({
          source: opts?.source ?? "classifier",
          title: trimmed,
          organization: opts?.organization,
          category: "internship",
          reason: "MISCLASSIFIED_FULLTIME",
          rawValue: trimmed,
        });
        return false;
      }
    }
  }

  // Must have an explicit internship marker if not already tagged
  const hasInternMarker = /\bintern(?:ship)?\b|\bpraktik(?:um)?\b|\bwerkstudent(?:in)?\b|\bapprentic(?:e|eship)\b/i.test(trimmed);
  if (!hasInternMarker && !opts?.explicitlyTagged) {
    return false;
  }

  // Check deadline > 12 months out
  if (opts?.deadline && isFarFutureDeadline(opts.deadline, opts.now)) {
    addToReviewQueue({
      source: opts?.source ?? "classifier",
      title: trimmed,
      organization: opts?.organization,
      category: "internship",
      reason: "FAR_FUTURE_DEADLINE",
      rawValue: opts.deadline,
    });
    return false;
  }

  return true;
}

/**
 * Normalise role title for fuzzy deduplication:
 * strips season ("Summer", "Winter", "Spring", "Fall"), years ("2025", "2026", "2027", "2028"),
 * and extra punctuation so that variants like:
 * "Software Engineer Intern", "Software Engineer Intern, Summer", "Software Engineer Intern - Winter 2026"
 * normalize to the identical canonical key.
 */
export function normalizeRoleTitle(title: string): string {
  if (!title) return "";
  return title
    .toLowerCase()
    // Remove parenthesized or comma/dash separated terms like "(Summer 2026)", ", Summer", "- Winter"
    .replace(/\b(?:summer|winter|spring|fall|autumn|cohort|batch|session)\b/gi, "")
    .replace(/\b202[4-9]\b/g, "")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}
