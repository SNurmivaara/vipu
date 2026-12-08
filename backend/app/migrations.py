"""Simple database migrations system.

Migrations are applied automatically on application startup.
Each migration runs once and is tracked in the _migrations table.
"""

import logging

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# List of migrations in order. Each migration has:
# - id: unique identifier (never change once released)
# - name: human-readable description
# - sql: the SQL to execute
MIGRATIONS: list[dict] = [
    {
        "id": "001_goals_v2",
        "name": "Simplify goal types and remove unused columns",
        "sql": """
            UPDATE goals SET goal_type = 'net_worth'
                WHERE goal_type = 'net_worth_target';
            UPDATE goals SET goal_type = 'savings_goal'
                WHERE goal_type = 'category_target';
            UPDATE goals SET goal_type = 'savings_rate'
                WHERE goal_type = 'category_rate';
            DELETE FROM goals WHERE goal_type = 'category_monthly';
            ALTER TABLE goals DROP COLUMN IF EXISTS tracking_period;
            ALTER TABLE goals DROP COLUMN IF EXISTS starting_value;
        """,
    },
    {
        "id": "002_deadlines_settings",
        "name": "Add payday_day to budget_settings",
        "sql": """
            ALTER TABLE budget_settings
                ADD COLUMN IF NOT EXISTS payday_day INTEGER DEFAULT 25;
        """,
    },
    {
        "id": "003_deadlines_income",
        "name": "Add deadline fields to income_items",
        "sql": """
            ALTER TABLE income_items
                ADD COLUMN IF NOT EXISTS due_day INTEGER DEFAULT 1;
            ALTER TABLE income_items
                ADD COLUMN IF NOT EXISTS frequency_value INTEGER DEFAULT 1;
            ALTER TABLE income_items
                ADD COLUMN IF NOT EXISTS frequency_unit VARCHAR(20) DEFAULT 'months';
            ALTER TABLE income_items
                ADD COLUMN IF NOT EXISTS start_date DATE;
            ALTER TABLE income_items
                ADD COLUMN IF NOT EXISTS end_date DATE;
            ALTER TABLE income_items
                ADD COLUMN IF NOT EXISTS is_ephemeral BOOLEAN DEFAULT FALSE;
            ALTER TABLE income_items
                ADD COLUMN IF NOT EXISTS archived_at TIMESTAMP WITH TIME ZONE;
        """,
    },
    {
        "id": "004_deadlines_expenses",
        "name": "Add deadline fields to expense_items",
        "sql": """
            ALTER TABLE expense_items
                ADD COLUMN IF NOT EXISTS due_day INTEGER DEFAULT 1;
            ALTER TABLE expense_items
                ADD COLUMN IF NOT EXISTS frequency_value INTEGER DEFAULT 1;
            ALTER TABLE expense_items
                ADD COLUMN IF NOT EXISTS frequency_unit VARCHAR(20) DEFAULT 'months';
            ALTER TABLE expense_items
                ADD COLUMN IF NOT EXISTS start_date DATE;
            ALTER TABLE expense_items
                ADD COLUMN IF NOT EXISTS end_date DATE;
            ALTER TABLE expense_items
                ADD COLUMN IF NOT EXISTS is_ephemeral BOOLEAN DEFAULT FALSE;
            ALTER TABLE expense_items
                ADD COLUMN IF NOT EXISTS archived_at TIMESTAMP WITH TIME ZONE;
        """,
    },
    {
        "id": "005_deadlines_accounts",
        "name": "Add payment_due_day to accounts for credit cards",
        "sql": """
            ALTER TABLE accounts
                ADD COLUMN IF NOT EXISTS payment_due_day INTEGER;
        """,
    },
    {
        "id": "006_forecasting_settings",
        "name": "Create forecasting_settings table for FIRE calculations",
        "sql": """
            CREATE TABLE IF NOT EXISTS forecasting_settings (
                id SERIAL PRIMARY KEY,
                inflation_pct NUMERIC(5,2) NOT NULL DEFAULT 2.0,
                safe_withdrawal_rate NUMERIC(5,2) NOT NULL DEFAULT 4.0,
                current_age INTEGER NOT NULL DEFAULT 30,
                target_retirement_age INTEGER NOT NULL DEFAULT 65,
                monthly_savings_override NUMERIC(12,2),
                annual_expenses_override NUMERIC(12,2),
                pension_accrued_monthly NUMERIC(12,2),
                pension_monthly_salary_override NUMERIC(12,2),
                pension_accrual_rate NUMERIC(5,2) NOT NULL DEFAULT 1.5,
                pension_full_age INTEGER NOT NULL DEFAULT 68,
                life_expectancy INTEGER NOT NULL DEFAULT 95,
                group_return_rates JSONB NOT NULL DEFAULT '{}',
                updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
            );
        """,
    },
    {
        "id": "007_pension_guarantee",
        "name": "Add pension guarantee (takuuelake) fields to forecasting_settings",
        "sql": """
            ALTER TABLE forecasting_settings
                ADD COLUMN IF NOT EXISTS
                pension_guarantee_enabled
                BOOLEAN NOT NULL DEFAULT FALSE;
            ALTER TABLE forecasting_settings
                ADD COLUMN IF NOT EXISTS
                pension_guarantee_amount
                NUMERIC(12,2) NOT NULL DEFAULT 990.0;
        """,
    },
    {
        "id": "008_budget_snapshots",
        "name": "Create budget snapshot tables for tracking budget over time",
        "sql": """
            CREATE TABLE IF NOT EXISTS budget_snapshots (
                id SERIAL PRIMARY KEY,
                date DATE NOT NULL,
                timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                current_balance NUMERIC(12,2) NOT NULL DEFAULT 0,
                change_from_previous NUMERIC(12,2) NOT NULL DEFAULT 0,
                notes VARCHAR(500),
                CONSTRAINT uq_budget_snapshot_date UNIQUE (date)
            );

            CREATE INDEX IF NOT EXISTS ix_budget_snapshots_date
                ON budget_snapshots (date);

            CREATE TABLE IF NOT EXISTS budget_balance_entries (
                id SERIAL PRIMARY KEY,
                snapshot_id INTEGER NOT NULL
                    REFERENCES budget_snapshots(id) ON DELETE CASCADE,
                account_id INTEGER
                    REFERENCES accounts(id) ON DELETE SET NULL,
                account_name VARCHAR(100) NOT NULL,
                balance NUMERIC(12,2) NOT NULL DEFAULT 0,
                is_credit BOOLEAN NOT NULL DEFAULT FALSE,
                CONSTRAINT uq_budget_entry_snapshot_account
                    UNIQUE (snapshot_id, account_id)
            );
        """,
    },
    {
        "id": "009_financial_roadmap",
        "name": "Sequential roadmap: goal priority/current_amount, drop savings_rate, "
        "retire savings-goal expense lines",
        "sql": """
            ALTER TABLE goals
                ADD COLUMN IF NOT EXISTS priority INTEGER;
            ALTER TABLE goals
                ADD COLUMN IF NOT EXISTS current_amount NUMERIC(12,2);
            DELETE FROM goals WHERE goal_type IN ('savings_rate', 'category_rate');
            UPDATE goals SET goal_type = 'savings_goal'
                WHERE goal_type = 'category_target';
            UPDATE goals g SET priority = sub.rn - 1
                FROM (
                    SELECT id, ROW_NUMBER() OVER (ORDER BY created_at) AS rn
                    FROM goals WHERE goal_type = 'savings_goal'
                ) sub
                WHERE g.id = sub.id;
            UPDATE expense_items SET archived_at = NOW()
                WHERE is_savings_goal = TRUE AND archived_at IS NULL;
        """,
    },
    {
        "id": "010_occurrence_overrides",
        "name": "Add settled/pending occurrence overrides to income and expenses",
        "sql": """
            ALTER TABLE income_items
                ADD COLUMN IF NOT EXISTS settled_occurrence DATE;
            ALTER TABLE income_items
                ADD COLUMN IF NOT EXISTS pending_occurrence DATE;
            ALTER TABLE expense_items
                ADD COLUMN IF NOT EXISTS settled_occurrence DATE;
            ALTER TABLE expense_items
                ADD COLUMN IF NOT EXISTS pending_occurrence DATE;
        """,
    },
    {
        "id": "011_anchor_day_week_recurrence",
        "name": "Pin day/week schedules to a start_date so their phase is stable",
        # A "day 15, every 2 weeks" schedule says nothing about which day 15 the
        # count runs from, so these items were generated relative to whichever
        # window asked for them: a weekly bill showed 8-12 and 8-19 in one pay
        # period, then jumped to 8-29 in the next, skipping 8-26. Pinning the
        # count to due_day of the current month fixes the cadence for good.
        "sql": """
            UPDATE expense_items
            SET start_date = date_trunc('month', CURRENT_DATE)::date + (
                LEAST(
                    due_day,
                    EXTRACT(DAY FROM (
                        date_trunc('month', CURRENT_DATE)
                        + INTERVAL '1 month' - INTERVAL '1 day'
                    ))::int
                ) - 1
            )
            WHERE frequency_unit IN ('days', 'weeks')
                AND start_date IS NULL
                AND is_ephemeral = FALSE;

            UPDATE income_items
            SET start_date = date_trunc('month', CURRENT_DATE)::date + (
                LEAST(
                    due_day,
                    EXTRACT(DAY FROM (
                        date_trunc('month', CURRENT_DATE)
                        + INTERVAL '1 month' - INTERVAL '1 day'
                    ))::int
                ) - 1
            )
            WHERE frequency_unit IN ('days', 'weeks')
                AND start_date IS NULL
                AND is_ephemeral = FALSE;
        """,
    },
    {
        "id": "012_contribution_group",
        "name": "Add contribution_group to forecasting_settings",
        # Monthly savings had no destination, so the projection credited new
        # money at the portfolio average. Naming the group it lands in lets
        # contributions compound at that group's rate instead.
        "sql": """
            ALTER TABLE forecasting_settings
                ADD COLUMN IF NOT EXISTS contribution_group VARCHAR(100);
        """,
    },
    {
        "id": "013_liability_terms",
        "name": "Add liability_terms to forecasting_settings",
        # Liabilities were opaque negative balances, so the projection grew
        # them at the portfolio return. Rate and payment per group let them
        # amortise instead.
        "sql": """
            ALTER TABLE forecasting_settings
                ADD COLUMN IF NOT EXISTS liability_terms JSONB NOT NULL DEFAULT '{}';
        """,
    },
    {
        "id": "014_swr_excluded_groups",
        "name": "Add swr_excluded_groups to forecasting_settings",
        # An owner-occupied home tracks its index and belongs in net worth, but
        # no one draws 4% a year from it.
        "sql": """
            ALTER TABLE forecasting_settings
                ADD COLUMN IF NOT EXISTS swr_excluded_groups
                JSONB NOT NULL DEFAULT '[]';
        """,
    },
    {
        "id": "015_liability_terms_by_category",
        "name": "Rekey liability_terms from group name to category name",
        # Two loans in one group rarely share a rate or a maturity, so terms
        # move down to the category. Each category inherits its group's rate
        # and a share of its payment pro-rata by balance, which leaves the
        # aggregate amortisation unchanged. Terms for a group with no balance
        # in the latest snapshot are dropped: there is no loan to attach them
        # to.
        #
        # The first statement is a no-op on a database that ran migration 013,
        # but create_all makes the column plain `json` on a fresh one, and the
        # `?` and `->` operators below need `jsonb`.
        "sql": """
            ALTER TABLE forecasting_settings
                ALTER COLUMN liability_terms TYPE JSONB
                USING liability_terms::jsonb;

            WITH latest AS (
                SELECT id FROM networth_snapshots
                ORDER BY year DESC, month DESC LIMIT 1
            ),
            owed AS (
                SELECT g.name AS group_name,
                       c.name AS category_name,
                       ABS(e.amount) AS amount
                FROM networth_entries e
                JOIN networth_categories c ON c.id = e.category_id
                JOIN networth_groups g ON g.id = c.group_id
                WHERE e.snapshot_id = (SELECT id FROM latest)
                  AND g.group_type = 'liability'
                  AND e.amount <> 0
            ),
            group_owed AS (
                SELECT group_name, SUM(amount) AS total
                FROM owed GROUP BY group_name
            ),
            rekeyed AS (
                SELECT o.category_name,
                       jsonb_build_object(
                           'rate_pct',
                           COALESCE(
                               (s.liability_terms -> o.group_name ->> 'rate_pct')
                                   ::numeric,
                               0
                           ),
                           'schedule', 'fixed',
                           'monthly_payment',
                           ROUND(
                               COALESCE(
                                   (s.liability_terms -> o.group_name
                                       ->> 'monthly_payment')::numeric,
                                   0
                               ) * o.amount / g.total,
                               2
                           )
                       ) AS terms
                FROM forecasting_settings s
                CROSS JOIN owed o
                JOIN group_owed g ON g.group_name = o.group_name
                WHERE s.liability_terms ? o.group_name
            )
            UPDATE forecasting_settings SET liability_terms = COALESCE(
                (SELECT jsonb_object_agg(category_name, terms) FROM rekeyed),
                '{}'::jsonb
            );
        """,
    },
    {
        "id": "016_retirement_taxes",
        "name": "Add capital gains and pension tax rates to forecasting_settings",
        # The FIRE number assumed every withdrawn euro was spendable and that a
        # gross TyEL pension was too. Both are taxed, so both are now charged.
        # Finnish defaults: 30% capital gains on the 60% of a sale the
        # hankintameno-olettama leaves taxable, and 15% on pension income.
        "sql": """
            ALTER TABLE forecasting_settings
                ADD COLUMN IF NOT EXISTS capital_gains_tax_pct
                NUMERIC(5,2) NOT NULL DEFAULT 30.0;
            ALTER TABLE forecasting_settings
                ADD COLUMN IF NOT EXISTS taxable_gain_pct
                NUMERIC(5,2) NOT NULL DEFAULT 60.0;
            ALTER TABLE forecasting_settings
                ADD COLUMN IF NOT EXISTS pension_tax_pct
                NUMERIC(5,2) NOT NULL DEFAULT 15.0;
        """,
    },
    {
        "id": "017_networth_market_split",
        "name": "Add tracks_market to net worth categories and contribution to entries",
        # Splits a snapshot's change into market movement and money saved.
        # Additive: no category tracks the market and no contribution is
        # recorded until the user sets them.
        "sql": """
            ALTER TABLE networth_categories
                ADD COLUMN IF NOT EXISTS tracks_market BOOLEAN NOT NULL DEFAULT FALSE;
            ALTER TABLE networth_entries
                ADD COLUMN IF NOT EXISTS contribution NUMERIC(12,2);
        """,
    },
    {
        "id": "018_shift_weekend_paydays",
        "name": "Add shift_weekend_paydays to budget_settings",
        # Opt-in: off by default, so no existing payday moves until the user
        # turns it on.
        "sql": """
            ALTER TABLE budget_settings
                ADD COLUMN IF NOT EXISTS shift_weekend_paydays
                BOOLEAN NOT NULL DEFAULT FALSE;
        """,
    },
]


def _ensure_migrations_table(session: Session) -> None:
    """Create the migrations tracking table if it doesn't exist."""
    session.execute(text("""
            CREATE TABLE IF NOT EXISTS _migrations (
                id VARCHAR(100) PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                applied_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
            )
        """))
    session.commit()


def _get_applied_migrations(session: Session) -> set[str]:
    """Get the set of already-applied migration IDs."""
    result = session.execute(text("SELECT id FROM _migrations"))
    return {row[0] for row in result.fetchall()}


def _apply_migration(session: Session, migration: dict) -> None:
    """Apply a single migration and record it.

    The migration and its recording are done in a single transaction.
    If any part fails, the entire migration is rolled back.
    """
    migration_id = migration["id"]
    migration_name = migration["name"]

    logger.info(f"Applying migration {migration_id}: {migration_name}")

    try:
        # Execute the migration SQL
        session.execute(text(migration["sql"]))

        # Record that this migration was applied
        session.execute(
            text("INSERT INTO _migrations (id, name) VALUES (:id, :name)"),
            {"id": migration_id, "name": migration_name},
        )
        session.commit()

        logger.info(f"Migration {migration_id} applied successfully")
    except Exception as e:
        session.rollback()
        logger.error(f"Migration {migration_id} failed: {e}")
        raise


def run_migrations(session: Session) -> int:
    """Run all pending migrations.

    Returns the number of migrations applied.
    Migrations only run on PostgreSQL (skipped for SQLite in tests).
    """
    # Skip migrations for SQLite (used in tests)
    dialect = session.bind.dialect.name if session.bind else "unknown"
    if dialect != "postgresql":
        logger.debug(f"Skipping migrations for {dialect} database")
        return 0

    _ensure_migrations_table(session)
    applied = _get_applied_migrations(session)

    count = 0
    for migration in MIGRATIONS:
        if migration["id"] not in applied:
            _apply_migration(session, migration)
            count += 1

    if count > 0:
        logger.info(f"Applied {count} migration(s)")
    else:
        logger.debug("No pending migrations")

    return count
