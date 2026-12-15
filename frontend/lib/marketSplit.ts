import { NetWorthSnapshot } from "@/types";
import { formatCurrencyRounded } from "./utils";

export interface MarketSplit {
  saved: number;
  market: number;
  /** Tracked categories without a contribution; non-empty means approximate. */
  missing: string[];
}

/**
 * The backend's split of a snapshot's change into money saved and market
 * movement, or null when it should not be shown. Mirrors _change_split_line in
 * backend/app/summary.py: hidden without a previous month (market_change null)
 * and when nothing tracks the market, where all of the change is saved and the
 * split would only repeat it. The values come from the backend unchanged.
 */
export function marketSplit(snapshot: NetWorthSnapshot): MarketSplit | null {
  if (snapshot.market_change === null || snapshot.market_change === undefined) {
    return null;
  }
  const missing = snapshot.contributions_missing ?? [];
  const tracked = snapshot.entries.some((e) => e.category?.tracks_market);
  if (!tracked && missing.length === 0) return null;
  return {
    saved: snapshot.saved_change ?? 0,
    market: snapshot.market_change,
    missing,
  };
}

/** Whole euros with an explicit + on gains (a loss carries its minus sign). */
export function formatSignedCurrencyRounded(value: number): string {
  return `${Math.round(value) > 0 ? "+" : ""}${formatCurrencyRounded(value)}`;
}
