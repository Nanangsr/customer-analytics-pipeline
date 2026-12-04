-- Grain: one calendar day with sales.
with orders as (

    select * from {{ ref('fct_orders') }}

),

first_purchase as (

    select
        customer_id,
        min(invoice_date) as first_date
    from orders
    where customer_id is not null
    group by customer_id

)

select
    orders.invoice_date                                as sales_date,
    count(*)                                           as orders,
    count(distinct orders.customer_id)                 as registered_customers,
    count(*) filter (where orders.customer_id is null) as guest_orders,
    count(distinct first_purchase.customer_id)         as new_customers,
    cast(sum(orders.revenue) as decimal(14, 2))        as revenue
from orders
left join first_purchase
    on orders.customer_id = first_purchase.customer_id
        and orders.invoice_date = first_purchase.first_date
group by orders.invoice_date
