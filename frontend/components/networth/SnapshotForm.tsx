"use client";

import { useState, useEffect, useMemo, useCallback } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import * as Select from "@radix-ui/react-select";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  NetWorthCategory,
  NetWorthEntryInput,
  NetWorthSnapshot,
  NetWorthGroup,
} from "@/types";
import { createSnapshot, updateSnapshot, getSnapshotPrefill, getPreviousEntries } from "@/lib/api";
import { formatCurrency, cn } from "@/lib/utils";
import { useToast } from "@/components/ui/Toast";
import { useNetWorthGroups, useNetWorthSnapshots } from "@/hooks/useNetWorth";

export interface SnapshotFormProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  categories: NetWorthCategory[];
  /** For editing an existing snapshot from the list */
  existingSnapshot?: NetWorthSnapshot | null;
}

/**
 * Normalize a name for matching by removing common suffixes/prefixes
 * and converting to lowercase. This helps match "Checking" with "Checking Account".
 */
function normalizeForMatch(name: string): string {
  return name
    .toLowerCase()
    .replace(/\s*(account|card|cards)\s*/gi, "")
    .trim();
}

/**
 * Find a matching category for a budget account name.
 * Uses normalized matching to handle variations like "Checking" vs "Checking Account".
 */
function findMatchingCategory(
  accountName: string,
  categories: NetWorthCategory[]
): NetWorthCategory | undefined {
  const normalizedAccountName = normalizeForMatch(accountName);

  // First try exact match (case-insensitive)
  const exactMatch = categories.find(
    (c) => c.name.toLowerCase() === accountName.toLowerCase()
  );
  if (exactMatch) return exactMatch;

  // Then try normalized match
  return categories.find(
    (c) => normalizeForMatch(c.name) === normalizedAccountName
  );
}

type AmountMap = Record<number, number>;

/** Balances as absolute values (liabilities are negated again on submit). */
function amountsOf(snapshot: NetWorthSnapshot): AmountMap {
  const result: AmountMap = {};
  snapshot.entries.forEach((entry) => {
    result[entry.category_id] = Math.abs(entry.amount);
  });
  return result;
}

/**
 * Signed contributions of every entry that has one, including entries whose
 * category no longer tracks the market, so that saving keeps them.
 */
function contributionsOf(snapshot: NetWorthSnapshot): AmountMap {
  const result: AmountMap = {};
  snapshot.entries.forEach((entry) => {
    if (entry.contribution !== null && entry.contribution !== undefined) {
      result[entry.category_id] = entry.contribution;
    }
  });
  return result;
}

/** Set a key from a number input, or remove it when the input is blank. */
function setOrClear(prev: AmountMap, id: number, raw: string): AmountMap {
  const parsed = parseFloat(raw);
  const next = { ...prev };
  if (Number.isNaN(parsed)) {
    delete next[id];
  } else {
    next[id] = parsed;
  }
  return next;
}

const MONTHS = [
  { value: 1, label: "January" },
  { value: 2, label: "February" },
  { value: 3, label: "March" },
  { value: 4, label: "April" },
  { value: 5, label: "May" },
  { value: 6, label: "June" },
  { value: 7, label: "July" },
  { value: 8, label: "August" },
  { value: 9, label: "September" },
  { value: 10, label: "October" },
  { value: 11, label: "November" },
  { value: 12, label: "December" },
];

export function SnapshotForm({
  open,
  onOpenChange,
  categories,
  existingSnapshot,
}: SnapshotFormProps) {
  const { data: groups = [] } = useNetWorthGroups();
  const { data: allSnapshots = [] } = useNetWorthSnapshots();
  const now = useMemo(() => new Date(), []);
  const [month, setMonth] = useState(existingSnapshot?.month ?? now.getMonth() + 1);
  const [year, setYear] = useState(existingSnapshot?.year ?? now.getFullYear());
  const [amounts, setAmounts] = useState<AmountMap>({});
  // Signed, kept apart from amounts: never negated, never copied or prefilled.
  const [contributions, setContributions] = useState<AmountMap>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isPrefilling, setIsPrefilling] = useState(false);
  const [isCopyingPrevious, setIsCopyingPrevious] = useState(false);

  const queryClient = useQueryClient();
  const { toast } = useToast();

  // Check if editing from snapshot list (fixed month/year)
  const isEditingFromList = !!existingSnapshot;

  // Find existing snapshot for current month/year selection
  const existingSnapshotForSelection = useMemo(() => {
    if (isEditingFromList) return null;
    return allSnapshots.find((s) => s.month === month && s.year === year) ?? null;
  }, [allSnapshots, month, year, isEditingFromList]);

  // Determine if we're updating (either from list or updating existing for selected month)
  const isUpdating = isEditingFromList || !!existingSnapshotForSelection;
  const snapshotToUpdate = isEditingFromList ? existingSnapshot : existingSnapshotForSelection;

  // Reset form when opening
  useEffect(() => {
    if (open) {
      if (existingSnapshot) {
        // Editing from snapshot list
        setMonth(existingSnapshot.month);
        setYear(existingSnapshot.year);
        setAmounts(amountsOf(existingSnapshot));
        setContributions(contributionsOf(existingSnapshot));
      } else {
        // New snapshot - start with current month
        setMonth(now.getMonth() + 1);
        setYear(now.getFullYear());
        setAmounts({});
        setContributions({});
      }
      setFormError(null);
    }
  }, [open, existingSnapshot, now]);

  // When month/year changes, load existing snapshot data if available
  useEffect(() => {
    if (!open || isEditingFromList) return;

    if (existingSnapshotForSelection) {
      setAmounts(amountsOf(existingSnapshotForSelection));
      setContributions(contributionsOf(existingSnapshotForSelection));
    } else {
      // New month - clear the form
      setAmounts({});
      setContributions({});
    }
    setFormError(null);
  }, [open, month, year, existingSnapshotForSelection, isEditingFromList]);

  const handlePrefillFromBudget = useCallback(async () => {
    setIsPrefilling(true);
    try {
      const prefillData = await getSnapshotPrefill();

      setAmounts((prev) => {
        const newAmounts = { ...prev };
        for (const item of prefillData) {
          const matchingCategory = findMatchingCategory(item.name, categories);
          if (matchingCategory) {
            newAmounts[matchingCategory.id] = item.amount;
          }
        }
        return newAmounts;
      });

      const matched = prefillData.filter((item) =>
        findMatchingCategory(item.name, categories) !== undefined
      ).length;

      toast({
        title: `Prefilled ${matched} of ${prefillData.length} accounts`,
        type: "success",
      });
    } catch {
      toast({ title: "Failed to load budget data", type: "error" });
    } finally {
      setIsPrefilling(false);
    }
  }, [categories, toast]);

  const handleCopyFromPrevious = useCallback(async () => {
    setIsCopyingPrevious(true);
    try {
      const prevData = await getPreviousEntries(year, month);
      const prevMonthName = MONTHS.find((m) => m.value === prevData.previous_month)?.label;

      setAmounts((prev) => {
        const newAmounts = { ...prev };
        // Copy entries from previous month (only for categories that exist)
        for (const [categoryIdStr, amount] of Object.entries(prevData.entries)) {
          const categoryId = Number(categoryIdStr);
          // Only copy if the category still exists
          if (categories.some((c) => c.id === categoryId)) {
            newAmounts[categoryId] = amount;
          }
        }
        return newAmounts;
      });

      const copiedCount = Object.keys(prevData.entries).filter((catId) =>
        categories.some((c) => c.id === Number(catId))
      ).length;

      toast({
        title: `Copied ${copiedCount} entries from ${prevMonthName}`,
        type: "success",
      });
    } catch {
      toast({ title: "No previous month data found", type: "error" });
    } finally {
      setIsCopyingPrevious(false);
    }
  }, [year, month, categories, toast]);

  const createMutation = useMutation({
    mutationFn: createSnapshot,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["networth-snapshots"] });
      queryClient.invalidateQueries({ queryKey: ["goals-progress"] });
      toast({ title: "Balances recorded", type: "success" });
      onOpenChange(false);
    },
    onError: () => {
      toast({ title: "Failed to record balances", type: "error" });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, entries }: { id: number; entries: NetWorthEntryInput[] }) =>
      updateSnapshot(id, { entries }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["networth-snapshots"] });
      queryClient.invalidateQueries({ queryKey: ["goals-progress"] });
      toast({ title: "Balances updated", type: "success" });
      onOpenChange(false);
    },
    onError: () => {
      toast({ title: "Failed to update balances", type: "error" });
    },
  });

  // Group categories by their group
  const categoriesByGroup = useMemo(() => {
    const result: Record<number, NetWorthCategory[]> = {};
    for (const group of groups) {
      result[group.id] = categories
        .filter((c) => c.group_id === group.id)
        .sort((a, b) => a.display_order - b.display_order);
    }
    return result;
  }, [categories, groups]);

  // Sort groups by display_order
  const sortedGroups = useMemo(() => {
    return [...groups].sort((a, b) => a.display_order - b.display_order);
  }, [groups]);

  const totals = useMemo(() => {
    let assets = 0;
    let liabilities = 0;

    categories.forEach((cat) => {
      const amount = amounts[cat.id] ?? 0;
      const group = groups.find((g) => g.id === cat.group_id);
      if (group?.group_type === "asset") {
        assets += amount;
      } else {
        liabilities += amount;
      }
    });

    return {
      assets,
      liabilities,
      netWorth: assets - liabilities,
    };
  }, [amounts, categories, groups]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();

    // A contribution belongs to an entry, so it needs a balance (0 is one).
    const orphaned = categories.filter(
      (cat) =>
        cat.tracks_market &&
        contributions[cat.id] !== undefined &&
        amounts[cat.id] === undefined
    );
    if (orphaned.length > 0) {
      const names = orphaned.map((cat) => cat.name).join(", ");
      setFormError(`Enter a balance for ${names}, or clear its money put in.`);
      return;
    }
    setFormError(null);

    const entries: NetWorthEntryInput[] = categories
      // A missing key means blank (not recorded); 0 is a real balance.
      .filter((cat) => amounts[cat.id] !== undefined)
      .map((cat) => {
        const group = groups.find((g) => g.id === cat.group_id);
        const isLiability = group?.group_type === "liability";
        return {
          category_id: cat.id,
          amount: isLiability ? -amounts[cat.id] : amounts[cat.id],
          // PUT replaces every entry, so send each stored contribution, also
          // those on categories that no longer show the input. Blank is null.
          contribution: contributions[cat.id] ?? null,
        };
      });

    if (isUpdating && snapshotToUpdate) {
      updateMutation.mutate({ id: snapshotToUpdate.id, entries });
    } else {
      createMutation.mutate({ month, year, entries });
    }
  };

  const years = useMemo(() => {
    const currentYear = now.getFullYear();
    return Array.from({ length: 5 }, (_, i) => currentYear - 2 + i);
  }, [now]);

  const isPending = createMutation.isPending || updateMutation.isPending;

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50" />
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-50 w-full max-w-lg max-h-[85vh] overflow-y-auto bg-white dark:bg-gray-900 rounded-lg shadow-xl p-6">
          <Dialog.Title className="text-lg font-semibold mb-4 text-gray-900 dark:text-gray-100">
            Record Balances
          </Dialog.Title>

          <form onSubmit={handleSubmit} className="space-y-6">
            {/* Month/Year Selection + Prefill Button */}
            <div className="flex gap-4 items-end">
              <div className="flex-1">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Month
                </label>
                <Select.Root
                  value={String(month)}
                  onValueChange={(val) => setMonth(Number(val))}
                  disabled={isEditingFromList}
                >
                  <Select.Trigger
                    className={cn(
                      "w-full px-3 py-2 border border-gray-300 dark:border-gray-700 rounded-md bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 text-left flex justify-between items-center",
                      isEditingFromList && "opacity-50 cursor-not-allowed"
                    )}
                  >
                    <Select.Value />
                    <Select.Icon className="text-gray-500">
                      <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                        <path
                          d="M3 4.5L6 7.5L9 4.5"
                          stroke="currentColor"
                          strokeWidth="1.5"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </svg>
                    </Select.Icon>
                  </Select.Trigger>
                  <Select.Portal>
                    <Select.Content className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-md shadow-lg z-[100] overflow-hidden">
                      <Select.Viewport className="p-1">
                        {MONTHS.map((m) => (
                          <Select.Item
                            key={m.value}
                            value={String(m.value)}
                            className="px-3 py-2 cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-700 rounded text-gray-900 dark:text-gray-100 outline-none"
                          >
                            <Select.ItemText>{m.label}</Select.ItemText>
                          </Select.Item>
                        ))}
                      </Select.Viewport>
                    </Select.Content>
                  </Select.Portal>
                </Select.Root>
              </div>
              <div className="flex-1">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Year
                </label>
                <Select.Root
                  value={String(year)}
                  onValueChange={(val) => setYear(Number(val))}
                  disabled={isEditingFromList}
                >
                  <Select.Trigger
                    className={cn(
                      "w-full px-3 py-2 border border-gray-300 dark:border-gray-700 rounded-md bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 text-left flex justify-between items-center",
                      isEditingFromList && "opacity-50 cursor-not-allowed"
                    )}
                  >
                    <Select.Value />
                    <Select.Icon className="text-gray-500">
                      <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                        <path
                          d="M3 4.5L6 7.5L9 4.5"
                          stroke="currentColor"
                          strokeWidth="1.5"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </svg>
                    </Select.Icon>
                  </Select.Trigger>
                  <Select.Portal>
                    <Select.Content className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-md shadow-lg z-[100] overflow-hidden">
                      <Select.Viewport className="p-1">
                        {years.map((y) => (
                          <Select.Item
                            key={y}
                            value={String(y)}
                            className="px-3 py-2 cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-700 rounded text-gray-900 dark:text-gray-100 outline-none"
                          >
                            <Select.ItemText>{y}</Select.ItemText>
                          </Select.Item>
                        ))}
                      </Select.Viewport>
                    </Select.Content>
                  </Select.Portal>
                </Select.Root>
              </div>
            </div>

            {/* Prefill buttons */}
            <div className="flex gap-2">
              <button
                type="button"
                onClick={handleCopyFromPrevious}
                disabled={isCopyingPrevious}
                className="flex-1 px-3 py-2 text-sm border border-gray-300 dark:border-gray-700 rounded-md text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-800 disabled:opacity-50"
              >
                {isCopyingPrevious ? "Loading..." : "Copy from previous month"}
              </button>
              <button
                type="button"
                onClick={handlePrefillFromBudget}
                disabled={isPrefilling}
                className="flex-1 px-3 py-2 text-sm border border-gray-300 dark:border-gray-700 rounded-md text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-800 disabled:opacity-50"
              >
                {isPrefilling ? "Loading..." : "Fill from budget"}
              </button>
            </div>

            {/* Update indicator */}
            {isUpdating && (
              <div className="p-3 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-md text-sm">
                <p className="text-amber-800 dark:text-amber-200">
                  Updating existing snapshot for {MONTHS.find((m) => m.value === month)?.label} {year}
                </p>
              </div>
            )}

            {/* Category Entries */}
            <div className="space-y-4">
              {sortedGroups.map((group) => {
                const cats = categoriesByGroup[group.id] || [];
                if (cats.length === 0) return null;

                const isLiability = group.group_type === "liability";

                return (
                  <GroupSection
                    key={group.id}
                    group={group}
                    categories={cats}
                    amounts={amounts}
                    setAmounts={setAmounts}
                    contributions={contributions}
                    setContributions={setContributions}
                    isLiability={isLiability}
                  />
                );
              })}
            </div>

            {/* Live Totals */}
            <div className="border-t border-gray-200 dark:border-gray-700 pt-4 space-y-1">
              <div className="flex justify-between text-sm">
                <span className="text-gray-600 dark:text-gray-400">Total Assets</span>
                <span className="text-emerald-600 dark:text-emerald-400 font-medium">
                  {formatCurrency(totals.assets)}
                </span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-gray-600 dark:text-gray-400">Total Liabilities</span>
                <span className="text-red-600 dark:text-red-400 font-medium">
                  {formatCurrency(totals.liabilities)}
                </span>
              </div>
              <div className="flex justify-between text-base font-semibold pt-2 border-t border-gray-200 dark:border-gray-700">
                <span className="text-gray-900 dark:text-gray-100">Net Worth</span>
                <span
                  className={cn(
                    totals.netWorth >= 0
                      ? "text-emerald-600 dark:text-emerald-400"
                      : "text-red-600 dark:text-red-400"
                  )}
                >
                  {formatCurrency(totals.netWorth)}
                </span>
              </div>
            </div>

            {formError && (
              <p role="alert" className="text-sm text-red-600 dark:text-red-400">
                {formError}
              </p>
            )}

            {/* Actions */}
            <div className="flex justify-end gap-3 pt-2">
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="px-4 py-2 text-sm text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200"
                >
                  Cancel
                </button>
              </Dialog.Close>
              <button
                type="submit"
                disabled={isPending}
                className="px-4 py-2 text-sm bg-blue-600 text-white rounded-md hover:bg-blue-700 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
              >
                {isPending ? "Saving..." : isUpdating ? "Update" : "Save"}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function GroupSection({
  group,
  categories,
  amounts,
  setAmounts,
  contributions,
  setContributions,
  isLiability,
}: {
  group: NetWorthGroup;
  categories: NetWorthCategory[];
  amounts: AmountMap;
  setAmounts: React.Dispatch<React.SetStateAction<AmountMap>>;
  contributions: AmountMap;
  setContributions: React.Dispatch<React.SetStateAction<AmountMap>>;
  isLiability: boolean;
}) {
  const inputClass = cn(
    "w-full px-3 py-1.5 text-right border rounded-md text-sm",
    "bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100",
    "border-gray-300 dark:border-gray-700",
    "focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
  );

  return (
    <div
      className={cn(
        "rounded-lg border p-3",
        isLiability
          ? "border-red-200 dark:border-red-900/50 bg-red-50/50 dark:bg-red-900/10"
          : "border-gray-200 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-800/30"
      )}
    >
      <div className="flex items-center gap-2 mb-3">
        <span
          className="w-3 h-3 rounded-full"
          style={{ backgroundColor: group.color }}
        />
        <span
          className={cn(
            "text-sm font-semibold uppercase tracking-wide",
            isLiability
              ? "text-red-600 dark:text-red-400"
              : "text-gray-500 dark:text-gray-400"
          )}
        >
          {group.name}
          {isLiability && " (liability)"}
        </span>
      </div>
      <div className="space-y-2">
        {categories.map((cat) => (
          <div key={cat.id} className="space-y-1">
            <div className="flex items-center gap-3">
              <label
                htmlFor={`cat-${cat.id}`}
                className="flex-1 text-sm text-gray-700 dark:text-gray-300"
              >
                {cat.name}
                {!cat.is_personal && (
                  <span className="ml-1 text-sm text-gray-400 dark:text-gray-500">
                    (company)
                  </span>
                )}
              </label>
              <div className="w-32">
                <input
                  type="number"
                  id={`cat-${cat.id}`}
                  value={amounts[cat.id] ?? ""}
                  onChange={(e) => {
                    const raw = e.target.value;
                    setAmounts((prev) => setOrClear(prev, cat.id, raw));
                  }}
                  min={0}
                  step={0.01}
                  placeholder="0,00"
                  className={inputClass}
                />
              </div>
            </div>
            {cat.tracks_market && (
              <div className="flex items-center gap-3">
                <div className="flex-1 pl-4 text-sm text-gray-500 dark:text-gray-400">
                  <label htmlFor={`contribution-${cat.id}`}>
                    <span className="sr-only">{cat.name}: </span>
                    Net money put in this month
                  </label>
                  <p id={`contribution-hint-${cat.id}`} className="text-xs">
                    Negative for a sale or withdrawal
                  </p>
                </div>
                <div className="w-32">
                  <input
                    type="number"
                    id={`contribution-${cat.id}`}
                    value={contributions[cat.id] ?? ""}
                    onChange={(e) => {
                      const raw = e.target.value;
                      setContributions((prev) => setOrClear(prev, cat.id, raw));
                    }}
                    step={0.01}
                    aria-describedby={`contribution-hint-${cat.id}`}
                    placeholder="Not recorded"
                    className={inputClass}
                  />
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
