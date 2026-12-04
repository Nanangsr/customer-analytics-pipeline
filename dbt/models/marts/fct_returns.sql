-- Grain: one cancelled product line from a registered customer.
select
    source_row,
    invoice_id,
    customer_id,
    stock_code,
    -quantity                            as units_returned,
    cast(-line_amount as decimal(14, 2)) as amount_returned,
    invoiced_at,
    invoice_date,
    batch_id
from {{ ref('stg_retail__invoice_lines') }}
where is_cancellation
    and not is_non_product
    and customer_id is not null
    and quantity < 0
