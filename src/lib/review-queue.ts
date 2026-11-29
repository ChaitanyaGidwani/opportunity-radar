import type { Category } from "./types";

export interface ReviewQueueItem {
  id?: string;
  source: string;
  title: string;
  organization?: string;
  category?: Category;
  reason:
    | "IMPLAUSIBLE_STIPEND_TOO_HIGH"
    | "IMPLAUSIBLE_STIPEND_TOO_LOW"
    | "INVALID_CURRENCY"
    | "MISCLASSIFIED_FULLTIME"
    | "FAR_FUTURE_DEADLINE"
    | "INVALID_PRIZE_POOL";
  rawValue?: string;
  detectedValue?: unknown;
  timestamp: string;
}

const reviewQueue: ReviewQueueItem[] = [];

export function addToReviewQueue(item: Omit<ReviewQueueItem, "timestamp">): void {
  reviewQueue.push({
    ...item,
    timestamp: new Date().toISOString(),
  });
}

export function getReviewQueue(): ReviewQueueItem[] {
  return [...reviewQueue];
}

export function clearReviewQueue(): void {
  reviewQueue.length = 0;
}
