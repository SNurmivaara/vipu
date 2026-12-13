import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Format a number as European currency (1 234,56 €)
 */
export function formatCurrency(value: number): string {
  const formatted = new Intl.NumberFormat("fi-FI", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
  return `${formatted} €`;
}

/**
 * Format a number as European currency, rounded-sm to whole euros (1 234 €)
 * No decimal places shown.
 */
export function formatCurrencyRounded(value: number): string {
  const formatted = new Intl.NumberFormat("fi-FI", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(Math.round(value));
  return `${formatted} €`;
}

/**
 * Format a percentage (26,5 %)
 */
export function formatPercentage(value: number): string {
  const formatted = new Intl.NumberFormat("fi-FI", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(value);
  return `${formatted} %`;
}

/**
 * Get color class for account balance
 * Green: > 0
 * Yellow: -500 to 0
 * Red: < -500
 */
export function getBalanceColor(balance: number): string {
  if (balance > 0) {
    return "text-emerald-700 dark:text-emerald-400";
  } else if (balance >= -500) {
    return "text-orange-600 dark:text-orange-400";
  } else {
    return "text-red-600 dark:text-red-400";
  }
}

/**
 * Parse European format number input (allows comma as decimal separator)
 */
export function parseEuropeanNumber(value: string): number {
  const normalized = value.replace(/\s/g, "").replace(",", ".");
  return parseFloat(normalized) || 0;
}

/**
 * Format an occurrence date the way the period lists show it: "25.8.", or
 * "25.8.2027" when it falls outside the current year.
 */
export function formatOccurrenceDate(isoDate: string): string {
  const date = new Date(isoDate);
  const day = date.getDate();
  const month = date.getMonth() + 1;
  const year = date.getFullYear();

  if (year !== new Date().getFullYear()) {
    return `${day}.${month}.${year}`;
  }
  return `${day}.${month}.`;
}

/**
 * Format a date string (ISO) to a short format (e.g., "Mar 25")
 */
export function formatDateShort(isoDate: string): string {
  const date = new Date(isoDate);
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}
