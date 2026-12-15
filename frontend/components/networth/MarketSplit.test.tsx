import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

import { NetWorthCategory, NetWorthGroup, NetWorthSnapshot } from "@/types";

import { SnapshotList } from "./SnapshotList";
import { SummaryCards } from "./SummaryCards";

vi.mock("@/lib/api", () => ({
  deleteSnapshot: vi.fn(),
  createSnapshot: vi.fn(),
  updateSnapshot: vi.fn(),
  getSnapshotPrefill: vi.fn(),
  getPreviousEntries: vi.fn(),
}));
vi.mock("@/components/ui/Toast", () => ({
  useToast: () => ({ toast: () => {} }),
}));
vi.mock("@/hooks/useNetWorth", () => ({
  useNetWorthGroups: () => ({ data: [] }),
  useNetWorthSnapshots: () => ({ data: [] }),
}));

// fi-FI groups thousands with a no-break space and writes minus as U+2212.
const normalize = (s: string | null) =>
  (s ?? "").replace(/\s/g, " ").replace(/−/g, "-");

const assets: NetWorthGroup = {
  id: 1,
  name: "Assets",
  group_type: "asset",
  color: "#22c55e",
  display_order: 0,
  created_at: "",
};
const debts: NetWorthGroup = { ...assets, id: 2, name: "Debts", group_type: "liability" };

function category(
  id: number,
  name: string,
  group: NetWorthGroup,
  tracks_market = false
): NetWorthCategory {
  return {
    id,
    name,
    group_id: group.id,
    group,
    is_personal: true,
    tracks_market,
    display_order: id,
    created_at: "",
  };
}

const investments = category(10, "Investments", assets, true);
const cash = category(11, "Cash", assets);
const loan = category(12, "Loan", debts);
const categories = [investments, cash, loan];

// The issue's example figures as the backend returns them: investments
// 100000 -> 103000 with 500 put in, cash 10000 -> 10200, loan -20000 -> -19700.
function snapshot(overrides: Partial<NetWorthSnapshot> = {}): NetWorthSnapshot {
  return {
    id: 2,
    month: 2,
    year: 1999,
    timestamp: "",
    total_assets: 113200,
    total_liabilities: -19700,
    net_worth: 93500,
    change_from_previous: 3500,
    change_percent: 3.89,
    personal_wealth: 93500,
    company_wealth: 0,
    market_change: 2500,
    saved_change: 1000,
    contributions_missing: [],
    entries: [
      { id: 1, category_id: 10, category: investments, amount: 103000, contribution: 500 },
      { id: 2, category_id: 11, category: cash, amount: 10200, contribution: null },
      { id: 3, category_id: 12, category: loan, amount: -19700, contribution: null },
    ],
    by_group: {},
    percentages: {},
    ...overrides,
  };
}

function renderList(s: NetWorthSnapshot) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SnapshotList snapshots={[s]} categories={categories} />
    </QueryClientProvider>
  );
  fireEvent.click(screen.getByText("February 1999"));
}

const splitText = () => normalize(screen.queryByText(/^Saved/)?.textContent ?? null);

describe("history row split", () => {
  it("shows saved and market with explicit signs", () => {
    renderList(snapshot());
    expect(splitText()).toBe("Saved +1 000 €, market +2 500 €");
    expect(screen.queryByText(/Approximate/)).not.toBeInTheDocument();
  });

  it("shows a market loss with its minus sign", () => {
    renderList(snapshot({ market_change: -2500, saved_change: 1000, change_from_previous: -1500 }));
    expect(splitText()).toBe("Saved +1 000 €, market -2 500 €");
  });

  it("says the split is approximate and names the missing categories", () => {
    renderList(snapshot({ contributions_missing: ["Investments", "Crypto"] }));
    expect(screen.getByText(/Approximate/)).toHaveTextContent(
      /no money put in recorded for Investments, Crypto/
    );
  });

  it("is hidden without a previous month", () => {
    renderList(snapshot({ market_change: null, saved_change: null }));
    expect(screen.queryByText(/^Saved/)).not.toBeInTheDocument();
  });

  it("is hidden when nothing tracks the market and nothing is missing", () => {
    const untracked = snapshot().entries.map((e) => ({
      ...e,
      category: { ...e.category, tracks_market: false },
    }));
    renderList(snapshot({ entries: untracked, market_change: 0, saved_change: 3500 }));
    expect(screen.queryByText(/^Saved/)).not.toBeInTheDocument();
  });
});

describe("latest change card split", () => {
  it("shows saved and market with explicit signs", () => {
    render(<SummaryCards snapshots={[snapshot()]} />);
    expect(splitText()).toBe("Saved +1 000 €, market +2 500 €");
  });

  it("marks an approximate split", () => {
    render(<SummaryCards snapshots={[snapshot({ contributions_missing: ["Investments"] })]} />);
    expect(splitText()).toBe("Saved +1 000 €, market +2 500 € (approximate)");
  });

  it("is hidden without a previous month", () => {
    render(
      <SummaryCards snapshots={[snapshot({ market_change: null, saved_change: null })]} />
    );
    expect(screen.queryByText(/^Saved/)).not.toBeInTheDocument();
  });
});
