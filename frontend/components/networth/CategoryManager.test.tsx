import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { NetWorthCategory, NetWorthGroup } from "@/types";
import { createCategory, updateCategory } from "@/lib/api";

import { CategoryManager } from "./CategoryManager";

vi.mock("@/lib/api", () => ({
  createCategory: vi.fn(),
  updateCategory: vi.fn(),
  deleteCategory: vi.fn(),
  createGroup: vi.fn(),
  updateGroup: vi.fn(),
  deleteGroup: vi.fn(),
}));
vi.mock("@/components/ui/Toast", () => ({
  useToast: () => ({ toast: () => {} }),
}));

const investments: NetWorthGroup = {
  id: 1,
  name: "Investments",
  group_type: "asset",
  color: "#22c55e",
  display_order: 0,
  created_at: "",
};
const debts: NetWorthGroup = { ...investments, id: 2, name: "Debts", group_type: "liability" };

vi.mock("@/hooks/useNetWorth", () => ({
  useNetWorthGroups: () => ({ data: [investments, debts] }),
}));

function category(
  id: number,
  name: string,
  group: NetWorthGroup,
  tracks_market: boolean
): NetWorthCategory {
  return {
    id,
    name,
    group_id: group.id,
    group,
    is_personal: true,
    tracks_market,
    display_order: 0,
    created_at: "",
  };
}

const funds = category(10, "Funds", investments, true);
const shares = category(11, "Shares", investments, false);
// Flagged through the API; the form never offers the flag for a liability.
const loan = category(12, "Loan", debts, true);

beforeAll(() => {
  // Radix Select uses browser APIs that jsdom lacks.
  Element.prototype.hasPointerCapture ??= () => false;
  Element.prototype.releasePointerCapture ??= () => {};
  Element.prototype.scrollIntoView ??= () => {};
});

function renderManager() {
  const client = new QueryClient();
  const invalidate = vi.spyOn(client, "invalidateQueries");
  render(
    <QueryClientProvider client={client}>
      <CategoryManager open onOpenChange={() => {}} categories={[funds, shares, loan]} />
    </QueryClientProvider>
  );
  fireEvent.mouseDown(screen.getByRole("tab", { name: "Categories" }));
  return { invalidate };
}

function editCategory(name: string) {
  const row = screen.getByText(name).parentElement!.parentElement!;
  fireEvent.click(within(row).getByTitle("Edit"));
}

const trackCheckbox = () => screen.queryByRole("checkbox", { name: "Tracks market" });

describe("CategoryManager tracks market", () => {
  beforeEach(() => {
    vi.mocked(updateCategory).mockReset().mockResolvedValue(funds);
    vi.mocked(createCategory).mockReset().mockResolvedValue(funds);
  });

  it("labels tracked categories in the list", () => {
    renderManager();
    const row = (name: string) => screen.getByText(name).parentElement!;
    expect(row("Funds")).toHaveTextContent("(tracks market)");
    expect(row("Shares")).not.toHaveTextContent("(tracks market)");
  });

  it("shows the stored flag with its hint and saves it off", async () => {
    const { invalidate } = renderManager();
    editCategory("Funds");
    const checkbox = trackCheckbox()!;
    expect(checkbox).toBeChecked();
    expect(checkbox).toHaveAccessibleDescription(
      "For funds, shares and crypto. Applies to past months too."
    );

    fireEvent.click(checkbox);
    fireEvent.click(screen.getByRole("button", { name: "Update" }));

    await waitFor(() => expect(updateCategory).toHaveBeenCalled());
    expect(vi.mocked(updateCategory).mock.calls[0]).toEqual([
      10,
      expect.objectContaining({ tracks_market: false }),
    ]);
    // The split is computed from the flag on read, so snapshots refetch.
    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({ queryKey: ["networth-snapshots"] })
    );
  });

  it("saves the flag on", async () => {
    renderManager();
    editCategory("Shares");
    expect(trackCheckbox()).not.toBeChecked();
    fireEvent.click(trackCheckbox()!);
    fireEvent.click(screen.getByRole("button", { name: "Update" }));
    await waitFor(() => expect(updateCategory).toHaveBeenCalled());
    expect(vi.mocked(updateCategory).mock.calls[0][1]).toMatchObject({
      tracks_market: true,
    });
  });

  it("is not offered for a liability, which always saves it off", async () => {
    renderManager();
    editCategory("Loan");
    expect(trackCheckbox()).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Update" }));
    await waitFor(() => expect(updateCategory).toHaveBeenCalled());
    expect(vi.mocked(updateCategory).mock.calls[0][1]).toMatchObject({
      tracks_market: false,
    });
  });

  it("defaults to off for a new category in an asset group", async () => {
    renderManager();
    fireEvent.click(screen.getByRole("button", { name: "+ Add Category" }));
    expect(trackCheckbox()).not.toBeInTheDocument();

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Crypto" } });
    fireEvent.keyDown(screen.getByRole("combobox"), { key: "Enter" });
    fireEvent.click(await screen.findByRole("option", { name: /Investments/ }));

    expect(trackCheckbox()).not.toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(createCategory).toHaveBeenCalled());
    expect(vi.mocked(createCategory).mock.calls[0][0]).toMatchObject({
      name: "Crypto",
      group_id: 1,
      tracks_market: false,
    });
  });
});
