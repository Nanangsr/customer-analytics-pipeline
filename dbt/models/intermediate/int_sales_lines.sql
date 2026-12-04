-- Product sales only: no cancellations, adjustments, non-product codes, zero prices or negative quantities.
select
    source_row,
    invoice_id,
    stock_code,
    description,
    quantity,
    unit_price,
    line_amount,
    invoiced_at,
    invoice_date,
    customer_id,
    country,
    batch_id,
    loaded_at
from {{ ref('stg_retail__invoice_lines') }}
where not is_cancellation
    and not is_accounting_adjustment
    and not is_non_product
    and quantity > 0
    and unit_price > 0
