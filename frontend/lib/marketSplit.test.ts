import { describe, expect, it } from "vitest";

import { NetWorthCategory, NetWorthSnapshot } from "@/types";

import { formatSignedCurrencyRounded, marketSplit } from "./marketSplit";

// fi-FI groups thousands with a no-break space and writes minus as U+2212.
const normalize = (s: string) => s.replace(/\s/g, " ").replace("−", "-");

function category(id: number, tracks_market: boolean): NetWorthCategory {
  return {
    id,
    name: `Category ${id}`,
    group_id: 1,
    group: {
      id: 1,
      name: "Assets",
      group_type: "asset",
      color: "#22c55e",
      display_order: 0,
      created_at: "",
    },
    is_personal: true,
    tracks_market,
    display_order: 0,
    created_at: "",
  };
}

// Example figures only.
function snapshot(overrides: Partial<NetWorthSnapshot> = {}): NetWorthSnapshot {
  return {
    id: 1,
    month: 2,
    year: 1999,
    timestamp: "",
    total_assets: 113200,
    total_liabilities: -19700,
    net_worth: 93500,
    change_from_previous: 3500,
    change_percent: 3.9,
    personal_wealth: 93500,
    company_wealth: 0,
    market_change: 2500,
    saved_change: 1000,
    contributions_missing: [],
    entries: [
      { id: 1, category_id: 1, category: category(1, true), amount: 103000, contribution: 500 },
      { id: 2, category_id: 2, category: category(2, false), amount: 10200, contribution: null },
    ],
    by_group: {},
    percentages: {},
    ...overrides,
  };
}

describe("marketSplit", () => {
  it("passes the backend's values through", () => {
    expect(marketSplit(snapshot())).toEqual({ saved: 1000, market: 2500, missing: [] });
  });

  it("is hidden without a previous month", () => {
    expect(
      marketSplit(snapshot({ market_change: null, saved_change: null }))
    ).toBeNull();
  });

  it("is hidden when nothing tracks the market and nothing is missing", () => {
    const untracked = snapshot().entries.map((e) => ({
      ...e,
      category: { ...e.category, tracks_market: false },
    }));
    expect(
      marketSplit(snapshot({ entries: untracked, market_change: 0, saved_change: 3500 }))
    ).toBeNull();
  });

  it("is shown for a tracked category that left the snapshot", () => {
    const untracked = snapshot().entries.map((e) => ({
      ...e,
      category: { ...e.category, tracks_market: false },
    }));
    expect(
      marketSplit(
        snapshot({ entries: untracked, contributions_missing: ["Category 9"] })
      )?.missing
    ).toEqual(["Category 9"]);
  });
});

describe("formatSignedCurrencyRounded", () => {
  it("writes an explicit plus on gains and keeps the minus on losses", () => {
    expect(normalize(formatSignedCurrencyRounded(1000))).toBe("+1 000 €");
    expect(normalize(formatSignedCurrencyRounded(-2500))).toBe("-2 500 €");
    expect(normalize(formatSignedCurrencyRounded(0))).toBe("0 €");
  });
});
