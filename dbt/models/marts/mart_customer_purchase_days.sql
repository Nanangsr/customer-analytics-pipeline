-- Grain: one customer and one day with at least one purchase. This is the
-- "transaction" unit used by BG/NBD and Gamma-Gamma (several invoices on one day count once).
select
    customer_id,
    invoice_date                         as purchase_date,
    count(*)                             as n_orders,
    cast(sum(revenue) as decimal(14, 2)) as revenue
from {{ ref('fct_orders') }}
where customer_id is not null
group by customer_id, invoice_date
