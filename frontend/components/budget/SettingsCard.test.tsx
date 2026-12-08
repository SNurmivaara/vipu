import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BudgetSettings } from "@/types";
import { updateSettings } from "@/lib/api";

import { SettingsCard } from "./SettingsCard";

vi.mock("@/lib/api", () => ({ updateSettings: vi.fn() }));
vi.mock("@/hooks/useInvalidateBudget", () => ({
  useInvalidateBudget: () => () => {},
}));
vi.mock("@/components/ui/Toast", () => ({
  useToast: () => ({ toast: () => {} }),
}));

const settings: BudgetSettings = {
  id: 1,
  tax_percentage: 25,
  updated_at: "2026-11-01T00:00:00",
  payday_day: 15,
  shift_weekend_paydays: false,
};

function renderCard(overrides: Partial<BudgetSettings> = {}) {
  const client = new QueryClient();
  return render(
    <QueryClientProvider client={client}>
      <SettingsCard settings={{ ...settings, ...overrides }} />
    </QueryClientProvider>
  );
}

describe("SettingsCard", () => {
  beforeEach(() => {
    vi.mocked(updateSettings).mockReset();
    vi.mocked(updateSettings).mockResolvedValue({
      ...settings,
      shift_weekend_paydays: true,
    });
  });

  it("saves the weekend payday toggle", async () => {
    renderCard();

    fireEvent.click(screen.getByRole("button", { name: "Edit budget settings" }));
    const toggle = screen.getByLabelText(
      "Weekend payday moves to the Friday before"
    );
    expect(toggle).not.toBeChecked();

    fireEvent.click(toggle);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updateSettings).toHaveBeenCalled());
    expect(vi.mocked(updateSettings).mock.calls[0][0]).toEqual({
      tax_percentage: 25,
      payday_day: 15,
      shift_weekend_paydays: true,
    });
  });

  it("shows when weekend paydays move", () => {
    renderCard({ shift_weekend_paydays: true });
    expect(
      screen.getByRole("button", { name: "Edit budget settings" })
    ).toHaveTextContent("15 (Fri if weekend)");
  });
});
