"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useInvalidateBudget } from "@/hooks/useInvalidateBudget";
import { ExpenseWithOccurrence, ExpenseFormData } from "@/types";
import { createExpense } from "@/lib/api";
import { formatCurrency, cn } from "@/lib/utils";
import {
  parseSchedulingFormValues,
  getSchedulingDefaultValues,
} from "@/lib/schedulingMode";
import { ExpensesSection, expenseFields } from "./ExpensesSection";
import { EditDialog } from "./EditDialog";
import { useToast } from "@/components/ui/Toast";

interface ExpensesGroupSectionProps {
  expensesBeforePayday: ExpenseWithOccurrence[];
  /** Bills falling due in the next pay period */
  nextPeriodTotal: number;
  expensesAfterPayday: ExpenseWithOccurrence[];
  /** Expenses that don't fall in either period (future scheduled) */
  expensesFuture?: ExpenseWithOccurrence[];
  defaultOpen?: boolean;
}

export function ExpensesGroupSection({
  expensesBeforePayday,
  nextPeriodTotal,
  expensesAfterPayday,
  expensesFuture = [],
  defaultOpen = false,
}: ExpensesGroupSectionProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const [isNewDialogOpen, setIsNewDialogOpen] = useState(false);
  const invalidateBudget = useInvalidateBudget();
  const { toast } = useToast();

  // The header reports one period, the same one the summary card and the
  // roadmap talk about. Adding the three subsections up instead would count an
  // item once per period it appears in and produce a number describing no
  // stretch of time at all.

  const createMutation = useMutation({
    mutationFn: createExpense,
    onSuccess: () => {
      invalidateBudget();
      toast({ title: "Expense created", type: "success" });
    },
    onError: () => {
      toast({ title: "Failed to create expense", type: "error" });
    },
  });

  const handleSave = (values: Record<string, string | number | boolean>) => {
    const scheduling = parseSchedulingFormValues(values, "expense_mode");

    const data: ExpenseFormData = {
      name: values.name as string,
      amount: values.amount as number,
      is_savings_goal: false,
      ...scheduling,
      archived_at: null,
    };

    createMutation.mutate(data);
  };

  return (
    <section className="bg-white dark:bg-gray-900 rounded-lg shadow-xs border border-gray-200 dark:border-gray-800">
      <div className="w-full px-4 py-3 flex items-center justify-between rounded-t-lg">
        <button
          type="button"
          onClick={() => setIsOpen(!isOpen)}
          className="flex items-center gap-3 hover:opacity-80 transition-opacity focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-blue-500 rounded-sm"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            className={cn(
              "text-gray-500 transition-transform",
              isOpen && "rotate-90"
            )}
          >
            <polyline points="9 18 15 12 9 6" />
          </svg>
          <span className="font-semibold text-gray-900 dark:text-gray-100">
            Expenses
          </span>
        </button>
        <div className="flex items-center gap-3">
          <span className="flex items-baseline gap-1.5">
            <span className="text-xs text-gray-400 dark:text-gray-500">
              next period
            </span>
            <span className="font-medium text-red-600 dark:text-red-400">
              {formatCurrency(-nextPeriodTotal)}
            </span>
          </span>
          <button
            type="button"
            aria-label="Add Expense"
            onClick={() => setIsNewDialogOpen(true)}
            className="text-sm text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300 px-3 py-2 -my-1 rounded-sm hover:bg-blue-50 dark:hover:bg-blue-900/20 focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-blue-500"
          >
            + Add
          </button>
        </div>
      </div>
      {isOpen && (
        <div className="border-t border-gray-200 dark:border-gray-800">
          <ExpensesSection
            expenses={expensesBeforePayday}
            title="This month"
            subsection
          />
          <ExpensesSection
            expenses={expensesAfterPayday}
            title="Next month"
            subsection
          />
          {expensesFuture.length > 0 && (
            <ExpensesSection
              expenses={expensesFuture}
              title="Future"
              subsection
            />
          )}
        </div>
      )}

      <EditDialog
        open={isNewDialogOpen}
        onOpenChange={setIsNewDialogOpen}
        title="Add Expense"
        fields={expenseFields}
        initialValues={{
          name: "",
          amount: 0,
          ...getSchedulingDefaultValues("expense_mode"),
        }}
        onSave={handleSave}
        isNew
      />
    </section>
  );
}
