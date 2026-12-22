-- Migration: Update customers table schema
-- 1. Add date_of_birth, pincode, customer_type, existing_insurance, existing_sum_insured
-- 2. Replace coverage_required with annual_premium_budget (INR) without reusing old coverage values
-- 3. Drop stored age column (age is calculated dynamically from date_of_birth)

BEGIN;

ALTER TABLE customers
    ADD COLUMN IF NOT EXISTS date_of_birth DATE,
    ADD COLUMN IF NOT EXISTS pincode VARCHAR(10),
    ADD COLUMN IF NOT EXISTS customer_type VARCHAR(20),
    ADD COLUMN IF NOT EXISTS existing_insurance BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS existing_sum_insured BIGINT,
    ADD COLUMN IF NOT EXISTS annual_premium_budget BIGINT;

-- Intentionally DO NOT copy coverage_required into annual_premium_budget:
-- coverage_required represented sum insured, whereas annual_premium_budget represents annual premium budget in INR.

ALTER TABLE customers
    DROP COLUMN IF EXISTS coverage_required,
    DROP COLUMN IF EXISTS age;

COMMIT;
