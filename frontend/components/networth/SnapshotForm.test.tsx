import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  NetWorthCategory,
  NetWorthEntry,
  NetWorthGroup,
  NetWorthSnapshot,
} from "@/types";
import {
  createSnapshot,
  getPreviousEntries,
  getSnapshotPrefill,
  updateSnapshot,
} from "@/lib/api";

import { SnapshotForm } from "./SnapshotForm";

vi.mock("@/lib/api", () => ({
  createSnapshot: vi.fn(),
  updateSnapshot: vi.fn(),
  getSnapshotPrefill: vi.fn(),
  getPreviousEntries: vi.fn(),
}));
vi.mock("@/components/ui/Toast", () => ({
  useToast: () => ({ toast: () => {} }),
}));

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

const funds = category(10, "Funds", assets, true);
const cash = category(11, "Cash", assets);
const loan = category(12, "Loan", debts);
// Tracked once; its stored contribution has no input now but must survive.
const oldFund = category(13, "Old fund", assets);
const categories = [funds, cash, loan, oldFund];

let snapshots: NetWorthSnapshot[] = [];
vi.mock("@/hooks/useNetWorth", () => ({
  useNetWorthGroups: () => ({ data: [assets, debts] }),
  useNetWorthSnapshots: () => ({ data: snapshots }),
}));

function entry(cat: NetWorthCategory, amount: number, contribution: number | null): NetWorthEntry {
  return { id: cat.id, category_id: cat.id, category: cat, amount, contribution };
}

// Example figures only.
function snapshot(
  month: number,
  year: number,
  entries: NetWorthEntry[],
  id = 1
): NetWorthSnapshot {
  return {
    id,
    month,
    year,
    timestamp: "",
    total_assets: 0,
    total_liabilities: 0,
    net_worth: 0,
    change_from_previous: 0,
    change_percent: 0,
    personal_wealth: 0,
    company_wealth: 0,
    market_change: null,
    saved_change: null,
    contributions_missing: [],
    entries,
    by_group: {},
    percentages: {},
  };
}

const recorded = snapshot(2, 1999, [
  entry(funds, 103000, 500),
  entry(cash, 10200, null),
  entry(loan, -19700, null),
  entry(oldFund, 2000, 300),
]);

function renderForm(existingSnapshot: NetWorthSnapshot | null = recorded) {
  const client = new QueryClient();
  return render(
    <QueryClientProvider client={client}>
      <SnapshotForm
        open
        onOpenChange={() => {}}
        categories={categories}
        existingSnapshot={existingSnapshot}
      />
    </QueryClientProvider>
  );
}

const contributionInput = (name: string) =>
  screen.getByLabelText(`${name}: Net money put in this month`);

function setValue(element: HTMLElement, value: string) {
  fireEvent.change(element, { target: { value } });
}

async function submittedEntries() {
  fireEvent.click(screen.getByRole("button", { name: /Update|Save/ }));
  await waitFor(() => expect(updateSnapshot).toHaveBeenCalled());
  return vi.mocked(updateSnapshot).mock.calls[0][1].entries;
}

describe("SnapshotForm contributions", () => {
  beforeEach(() => {
    snapshots = [];
    vi.mocked(updateSnapshot).mockReset().mockResolvedValue(recorded);
    vi.mocked(createSnapshot).mockReset().mockResolvedValue(recorded);
    vi.mocked(getPreviousEntries).mockReset();
    vi.mocked(getSnapshotPrefill).mockReset();
  });

  it("offers a contribution input only for tracked categories", () => {
    renderForm();
    expect(contributionInput("Funds")).toHaveValue(500);
    expect(
      screen.queryByLabelText("Cash: Net money put in this month")
    ).not.toBeInTheDocument();
    expect(
      screen.queryByLabelText("Old fund: Net money put in this month")
    ).not.toBeInTheDocument();
  });

  it("keeps every contribution when saved unchanged", async () => {
    renderForm();
    expect(await submittedEntries()).toEqual([
      { category_id: 10, amount: 103000, contribution: 500 },
      { category_id: 11, amount: 10200, contribution: null },
      { category_id: 12, amount: -19700, contribution: null },
      { category_id: 13, amount: 2000, contribution: 300 },
    ]);
  });

  it.each([
    ["", null],
    ["0", 0],
    ["-250.5", -250.5],
  ])("sends %j as %j", async (input, expected) => {
    renderForm();
    setValue(contributionInput("Funds"), input);
    const entries = await submittedEntries();
    expect(entries.find((e) => e.category_id === 10)?.contribution).toBe(expected);
  });

  it("shows a stored zero as 0 and a null as blank", () => {
    const { unmount } = renderForm(snapshot(2, 1999, [entry(funds, 103000, 0)]));
    expect(contributionInput("Funds")).toHaveValue(0);
    unmount();
    renderForm(snapshot(2, 1999, [entry(funds, 103000, null)], 2));
    expect(contributionInput("Funds")).toHaveValue(null);
  });

  it("blocks a contribution without a balance and names the category", async () => {
    renderForm();
    setValue(screen.getByLabelText("Funds"), "");
    fireEvent.click(screen.getByRole("button", { name: "Update" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Funds");
    expect(updateSnapshot).not.toHaveBeenCalled();
  });

  it("saves a zero balance with a negative contribution", async () => {
    renderForm();
    setValue(screen.getByLabelText("Funds"), "0");
    setValue(contributionInput("Funds"), "-500");
    const entries = await submittedEntries();
    expect(entries.find((e) => e.category_id === 10)).toEqual({
      category_id: 10,
      amount: 0,
      contribution: -500,
    });
  });

  it("leaves contributions out of the totals", () => {
    renderForm();
    const totalAssets = () =>
      screen.getByText("Total Assets").nextElementSibling?.textContent;
    const before = totalAssets();
    setValue(contributionInput("Funds"), "99999");
    expect(totalAssets()).toBe(before);
  });

  it("does not change contributions when copying the previous month", async () => {
    vi.mocked(getPreviousEntries).mockResolvedValue({
      previous_month: 1,
      previous_year: 1999,
      entries: { 10: 100000, 13: 1500 },
    });
    renderForm();
    fireEvent.click(screen.getByRole("button", { name: "Copy from previous month" }));
    await waitFor(() => expect(screen.getByLabelText("Funds")).toHaveValue(100000));
    expect(contributionInput("Funds")).toHaveValue(500);
    const entries = await submittedEntries();
    expect(entries.find((e) => e.category_id === 13)?.contribution).toBe(300);
  });

  it("does not fill in contributions from the budget", async () => {
    vi.mocked(getSnapshotPrefill).mockResolvedValue([
      { name: "Funds", amount: 1234, is_liability: false },
    ]);
    renderForm(snapshot(2, 1999, [entry(funds, 103000, null)]));
    fireEvent.click(screen.getByRole("button", { name: "Fill from budget" }));
    await waitFor(() => expect(screen.getByLabelText("Funds")).toHaveValue(1234));
    expect(contributionInput("Funds")).toHaveValue(null);
  });

  it("loads the selected month's contributions, or blanks without a snapshot", async () => {
    const now = new Date();
    snapshots = [
      snapshot(now.getMonth() + 1, now.getFullYear(), [entry(funds, 50000, 750)], 5),
    ];
    const { rerender } = renderForm(null);
    expect(contributionInput("Funds")).toHaveValue(750);

    // The month picker is a Radix Select; switching months changes which
    // snapshot matches the selection, so drop the match to stand in for it.
    snapshots = [];
    await act(async () => {
      rerender(
        <QueryClientProvider client={new QueryClient()}>
          <SnapshotForm open onOpenChange={() => {}} categories={categories} />
        </QueryClientProvider>
      );
    });
    expect(contributionInput("Funds")).toHaveValue(null);
  });
});
