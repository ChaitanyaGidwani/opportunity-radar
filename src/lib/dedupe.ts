import type { Opportunity } from "./types";
import { slugify, uniq } from "./utils";
import { normalizeRoleTitle } from "./classify";

// Live sources outrank curated seed/fallback when the same item appears twice.
const SOURCE_PRIORITY: Record<string, number> = {
  devpost: 10,
  devfolio: 10,
  unstop: 9,
  mlh: 9,
  codeforces: 8,
  codechef: 8,
  kaggle: 8,
  greenhouse: 7,
  arbeitnow: 6,
  adzuna: 6,
  scholarships: 5,
  luma: 5,
  seed: 1,
};

function priority(source: string): number {
  return SOURCE_PRIORITY[source] ?? 4;
}

/** Cross-source near-duplicate key: category + normalised title + org. */
function dupKey(o: Opportunity): string {
  const normTitle = normalizeRoleTitle(o.title);
  const t = slugify(normTitle).split("-").slice(0, 6).join("-");
  const org = slugify(o.organization ?? "");
  return `${o.category}:${t}:${org}`;
}

/**
 * Two-pass dedupe: exact id (source + canonical URL), then cross-source by a
 * normalised title+org key, keeping the canonical record and merging tags/sources.
 * Collapses variants like "Software Engineer Intern", "Software Engineer Intern, Summer",
 * "Software Engineer Intern, Winter" into a single canonical listing.
 */
export function dedupeOpportunities(opps: Opportunity[]): Opportunity[] {
  const byId = new Map<string, Opportunity>();
  for (const o of opps) {
    const existing = byId.get(o.id);
    if (!existing || priority(o.source) > priority(existing.source)) byId.set(o.id, o);
  }

  const byKey = new Map<string, Opportunity>();
  for (const o of byId.values()) {
    const key = dupKey(o);
    const existing = byKey.get(key);
    if (!existing) {
      byKey.set(key, o);
      continue;
    }
    // Keep canonical:
    // 1. Higher priority source
    // 2. Tie-break on presence of deadline
    // 3. Tie-break on cleaner/shorter title (e.g. "Software Engineer Intern" over "Software Engineer Intern, Summer")
    const pa = priority(o.source);
    const pe = priority(existing.source);
    let keepNew = false;
    if (pa > pe) {
      keepNew = true;
    } else if (pa === pe) {
      if (o.deadline && !existing.deadline) {
        keepNew = true;
      } else if (!o.deadline && existing.deadline) {
        keepNew = false;
      } else if (o.title.length < existing.title.length) {
        keepNew = true;
      }
    }

    const canonical = keepNew ? { ...o } : { ...existing };
    const other = keepNew ? existing : o;

    // Merge tags
    canonical.tags = uniq([...canonical.tags, ...other.tags]);

    // Keep best stipend/prize values if available
    if (canonical.stipendMin == null && other.stipendMin != null) {
      canonical.stipendMin = other.stipendMin;
      canonical.stipendMax = other.stipendMax;
      canonical.stipendPeriod = other.stipendPeriod;
      canonical.currency = other.currency;
    }

    byKey.set(key, canonical);
  }

  return Array.from(byKey.values());
}
