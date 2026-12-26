import type { Page } from "@playwright/test";
import { test, expect, eur, RUN, type Api } from "./fixtures";

test("net worth page loads with a recorded snapshot", async ({ page, api }) => {
  const group = await api.seed<{ id: number }>("/api/networth/groups", {
    name: `${RUN} cash`,
    group_type: "asset",
  });
  const category = await api.seed<{ id: number }>("/api/networth/categories", {
    name: `${RUN} savings`,
    group_id: group.id,
  });
  // A year no real snapshot uses, so the seed cannot collide with user data.
  await api.seed("/api/networth", {
    year: 1999,
    month: 1,
    entries: [{ category_id: category.id, amount: 5432.1 }],
  });

  await page.goto("/networth");

  await expect(page.getByRole("heading", { name: "Wealth" })).toBeVisible();
  await expect(
    page.getByText("Net Worth", { exact: true }).first()
  ).toBeVisible();
  const row = page.getByText("January 1999").locator("xpath=ancestor::div[2]");
  await expect(row).toContainText(eur(5432.1, 0));
});

async function seedSnapshot(api: Api) {
  const assets = await api.seed<{ id: number }>("/api/networth/groups", {
    name: `${RUN} zero cash`,
    group_type: "asset",
  });
  const liabilities = await api.seed<{ id: number }>("/api/networth/groups", {
    name: `${RUN} zero credit`,
    group_type: "liability",
  });
  const checking = await api.seed<{ id: number }>("/api/networth/categories", {
    name: `${RUN} zero checking`,
    group_id: assets.id,
  });
  const card = await api.seed<{ id: number }>("/api/networth/categories", {
    name: `${RUN} zero card`,
    group_id: liabilities.id,
  });
  await api.seed("/api/networth", {
    year: 1999,
    month: 2,
    entries: [
      { category_id: checking.id, amount: 1000 },
      { category_id: card.id, amount: -100 },
    ],
  });
  return { checking, card };
}

async function openEdit(page: Page) {
  await page.goto("/networth");
  // The third ancestor is the history row, which holds the label and the buttons.
  const row = page.getByText("February 1999").locator("xpath=ancestor::div[3]");
  await row.getByTitle("Edit").click();
  return page.getByRole("dialog");
}

interface SnapshotDetail {
  entries: { category_id: number; amount: number }[];
}

test("net worth form saves a zero balance", async ({ page, api }) => {
  const { checking, card } = await seedSnapshot(api);

  let dialog = await openEdit(page);
  await dialog.getByLabel(`${RUN} zero card`).fill("0");
  await dialog.getByRole("button", { name: "Update" }).click();
  await expect(dialog).toBeHidden();

  const snapshot = await api.get<SnapshotDetail>("/api/networth/1999/2");
  expect(snapshot.entries).toHaveLength(2);
  expect(snapshot.entries.find((e) => e.category_id === card.id)?.amount).toBe(0);
  expect(snapshot.entries.find((e) => e.category_id === checking.id)?.amount).toBe(
    1000
  );

  dialog = await openEdit(page);
  await expect(dialog.getByLabel(`${RUN} zero card`)).toHaveValue("0");
});

test("net worth form drops a cleared field", async ({ page, api }) => {
  const { checking } = await seedSnapshot(api);

  const dialog = await openEdit(page);
  await dialog.getByLabel(`${RUN} zero card`).fill("");
  await dialog.getByRole("button", { name: "Update" }).click();
  await expect(dialog).toBeHidden();

  const snapshot = await api.get<SnapshotDetail>("/api/networth/1999/2");
  expect(snapshot.entries.map((e) => e.category_id)).toEqual([checking.id]);
});

// Money saved vs market movement (example figures only). Each test uses its own
// months of 1998 with a free month before them, so no other test's snapshot is
// the previous month that the split compares against.

interface SplitDetail {
  entries: { category_id: number; amount: number; contribution: number | null }[];
  market_change: number | null;
  saved_change: number | null;
}

async function seedTracked(api: Api, label: string, tracked: boolean) {
  const assets = await api.seed<{ id: number }>("/api/networth/groups", {
    name: `${RUN} ${label} assets`,
    group_type: "asset",
  });
  const debts = await api.seed<{ id: number }>("/api/networth/groups", {
    name: `${RUN} ${label} debts`,
    group_type: "liability",
  });
  const funds = await api.seed<{ id: number }>("/api/networth/categories", {
    name: `${RUN} ${label} funds`,
    group_id: assets.id,
    tracks_market: tracked,
  });
  const cash = await api.seed<{ id: number }>("/api/networth/categories", {
    name: `${RUN} ${label} cash`,
    group_id: assets.id,
  });
  const loan = await api.seed<{ id: number }>("/api/networth/categories", {
    name: `${RUN} ${label} loan`,
    group_id: debts.id,
  });
  return { assets, funds, cash, loan };
}

/** The issue's example: two months whose change splits into +1 000 saved, +2 500 market. */
async function seedExample(api: Api, label: string, month: number, tracked: boolean) {
  const { funds, cash, loan } = await seedTracked(api, label, tracked);
  await api.seed("/api/networth", {
    year: 1998,
    month,
    entries: [
      { category_id: funds.id, amount: 100000, contribution: 0 },
      { category_id: cash.id, amount: 10000 },
      { category_id: loan.id, amount: -20000 },
    ],
  });
  await api.seed("/api/networth", {
    year: 1998,
    month: month + 1,
    entries: [
      { category_id: funds.id, amount: 103000, contribution: 500 },
      { category_id: cash.id, amount: 10200 },
      { category_id: loan.id, amount: -19700 },
    ],
  });
  return { funds, cash, loan };
}

function historyRow(page: Page, label: string) {
  return page.getByText(label, { exact: true }).locator("xpath=ancestor::div[3]");
}

async function openEditFor(page: Page, label: string) {
  await page.goto("/networth");
  await historyRow(page, label).getByTitle("Edit").click();
  return page.getByRole("dialog");
}

const contributionLabel = (name: string) => `${name}: Net money put in this month`;

test("net worth form keeps contributions it does not show", async ({ page, api }) => {
  const { funds, cash } = await seedTracked(api, "keep", true);
  // Cash once tracked the market: its stored contribution has no input now.
  await api.seed("/api/networth", {
    year: 1998,
    month: 1,
    entries: [
      { category_id: funds.id, amount: 103000, contribution: 500 },
      { category_id: cash.id, amount: 10000, contribution: 200 },
    ],
  });

  const dialog = await openEditFor(page, "January 1998");
  await expect(
    dialog.getByLabel(contributionLabel(`${RUN} keep funds`), { exact: true })
  ).toHaveValue("500");
  await expect(
    dialog.getByLabel(contributionLabel(`${RUN} keep cash`), { exact: true })
  ).toHaveCount(0);
  await dialog.getByRole("button", { name: "Update" }).click();
  await expect(dialog).toBeHidden();

  const snapshot = await api.get<SplitDetail>("/api/networth/1998/1");
  const byId = (id: number) => snapshot.entries.find((e) => e.category_id === id);
  expect(byId(funds.id)?.contribution).toBe(500);
  expect(byId(cash.id)?.contribution).toBe(200);
});

test("net worth form round-trips negative, zero and blank contributions", async ({
  page,
  api,
}) => {
  const groups = await seedTracked(api, "trip", true);
  const assets = groups.assets.id;
  const more = await api.seed<{ id: number }>("/api/networth/categories", {
    name: `${RUN} trip shares`,
    group_id: assets,
    tracks_market: true,
  });
  const crypto = await api.seed<{ id: number }>("/api/networth/categories", {
    name: `${RUN} trip crypto`,
    group_id: assets,
    tracks_market: true,
  });
  await api.seed("/api/networth", {
    year: 1998,
    month: 3,
    entries: [
      { category_id: groups.funds.id, amount: 5000, contribution: 100 },
      { category_id: more.id, amount: 5000, contribution: 100 },
      { category_id: crypto.id, amount: 5000, contribution: 100 },
    ],
  });

  let dialog = await openEditFor(page, "March 1998");
  const input = (name: string) =>
    dialog.getByLabel(contributionLabel(`${RUN} trip ${name}`), { exact: true });
  await input("funds").fill("-250.5");
  await input("shares").fill("0");
  await input("crypto").fill("");
  await dialog.getByRole("button", { name: "Update" }).click();
  await expect(dialog).toBeHidden();

  const snapshot = await api.get<SplitDetail>("/api/networth/1998/3");
  const byId = (id: number) => snapshot.entries.find((e) => e.category_id === id);
  expect(byId(groups.funds.id)?.contribution).toBe(-250.5);
  expect(byId(more.id)?.contribution).toBe(0);
  expect(byId(crypto.id)?.contribution).toBeNull();

  dialog = await openEditFor(page, "March 1998");
  await expect(input("funds")).toHaveValue("-250.5");
  await expect(input("shares")).toHaveValue("0");
  await expect(input("crypto")).toHaveValue("");
});

test("net worth form blocks a contribution without a balance", async ({ page, api }) => {
  const { funds } = await seedTracked(api, "orphan", true);
  await api.seed("/api/networth", {
    year: 1998,
    month: 5,
    entries: [{ category_id: funds.id, amount: 1000, contribution: 100 }],
  });

  const dialog = await openEditFor(page, "May 1998");
  await dialog.getByLabel(`${RUN} orphan funds`, { exact: true }).fill("");
  await dialog.getByRole("button", { name: "Update" }).click();
  await expect(dialog.getByRole("alert")).toContainText(`${RUN} orphan funds`);
  await expect(dialog).toBeVisible();

  const snapshot = await api.get<SplitDetail>("/api/networth/1998/5");
  expect(snapshot.entries[0]).toMatchObject({ amount: 1000, contribution: 100 });
});

test("net worth history shows the example split", async ({ page, api }) => {
  await seedExample(api, "example", 7, true);

  await page.goto("/networth");
  await page.getByText("August 1998", { exact: true }).click();
  const expanded = historyRow(page, "August 1998").locator("xpath=following-sibling::div[1]");
  await expect(expanded).toContainText(
    `Saved +${eur(1000, 0)}, market +${eur(2500, 0)}`
  );
});

test("marking a category as tracking the market updates the split", async ({
  page,
  api,
}) => {
  await seedExample(api, "toggle", 10, false);

  await page.goto("/networth");
  await page.getByText("November 1998", { exact: true }).click();
  const expanded = historyRow(page, "November 1998").locator(
    "xpath=following-sibling::div[1]"
  );
  await expect(expanded).toBeVisible();
  await expect(expanded).not.toContainText("Saved");

  await page.locator('button[aria-haspopup="menu"]').first().click();
  await page.getByRole("menuitem", { name: "Manage categories" }).click();
  const manager = page.getByRole("dialog");
  await manager.getByRole("tab", { name: "Categories" }).click();
  await manager
    .getByText(`${RUN} toggle funds`, { exact: true })
    .locator("xpath=ancestor::div[2]")
    .getByTitle("Edit")
    .click();
  await manager.getByRole("checkbox", { name: "Tracks market" }).check();
  await manager.getByRole("button", { name: "Update" }).click();
  await expect(
    manager.getByText(`${RUN} toggle funds`, { exact: true }).locator("xpath=..")
  ).toContainText("(tracks market)");
  await page.keyboard.press("Escape");

  await expect(expanded).toContainText(
    `Saved +${eur(1000, 0)}, market +${eur(2500, 0)}`
  );
});
