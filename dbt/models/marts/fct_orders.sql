-- Grain: one invoice (order). Guests (no customer id) are kept for revenue totals.
select
    invoice_id,
    any_value(customer_id)                   as customer_id,
    min(invoiced_at)                         as invoiced_at,
    min(invoice_date)                        as invoice_date,
    any_value(country)                       as country,
    count(*)                                 as n_lines,
    count(distinct stock_code)               as n_products,
    sum(quantity)                            as units,
    cast(sum(line_amount) as decimal(14, 2)) as revenue,
    max(batch_id)                            as batch_id
from {{ ref('fct_order_lines') }}
group by invoice_id
