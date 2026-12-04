{{
    config(
        materialized = 'incremental',
        unique_key = 'source_row',
        incremental_strategy = 'delete+insert',
        on_schema_change = 'fail'
    )
}}
-- Grain: one valid product sales line. Each run inserts only batches newer than
-- what the table already holds, so a daily run touches a few thousand rows, not a million.
select
    source_row,
    invoice_id,
    customer_id,
    stock_code,
    description,
    quantity,
    unit_price,
    line_amount,
    invoiced_at,
    invoice_date,
    country,
    batch_id,
    loaded_at
from {{ ref('int_sales_lines') }}
{% if is_incremental() %}
    where batch_id > (select coalesce(max(batch_id), 0) from {{ this }})
{% endif %}
