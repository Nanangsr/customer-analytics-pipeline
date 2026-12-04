-- One row per registered customer for survival analysis.
-- Churn is declared once a customer goes {{ var('churn_inactivity_days') }} days without buying.
--   churned customers: duration = (last - first purchase) + threshold, event = 1
--   still active:      duration = cutoff - first purchase,             event = 0 (censored)
-- Covariates describe only the first order, so they are known at acquisition time.
{% set threshold = var('churn_inactivity_days') %}

with orders as (

    select * from {{ ref('fct_orders') }}
    where customer_id is not null

),

cutoff as (

    select max(invoice_date) as as_of_date from orders

),

first_order as (

    select
        customer_id,
        arg_min(revenue, struct_pack(t := invoiced_at, i := invoice_id))    as first_order_revenue,
        arg_min(units, struct_pack(t := invoiced_at, i := invoice_id))      as first_order_units,
        arg_min(n_products, struct_pack(t := invoiced_at, i := invoice_id)) as first_order_products,
        arg_min(country, struct_pack(t := invoiced_at, i := invoice_id))    as first_country
    from orders
    group by customer_id

),

span as (

    select
        customer_id,
        min(invoice_date) as first_purchase_date,
        max(invoice_date) as last_purchase_date,
        count(*)          as n_orders
    from orders
    group by customer_id

)

select
    span.customer_id,
    span.first_purchase_date,
    span.last_purchase_date,
    cutoff.as_of_date,
    span.n_orders,
    cast(date_diff('day', span.last_purchase_date, cutoff.as_of_date) as integer)     as days_since_last_purchase,
    (date_diff('day', span.last_purchase_date, cutoff.as_of_date) >= {{ threshold }}) as churned,
    cast(
        case
            when date_diff('day', span.last_purchase_date, cutoff.as_of_date) >= {{ threshold }}
                then date_diff('day', span.first_purchase_date, span.last_purchase_date) + {{ threshold }}
            else date_diff('day', span.first_purchase_date, cutoff.as_of_date)
        end as integer
    )                                                                                 as duration_days,
    cast(first_order.first_order_revenue as double)                                   as first_order_revenue,
    first_order.first_order_units,
    first_order.first_order_products,
    first_order.first_country,
    (first_order.first_country = 'United Kingdom')                                    as is_uk,
    cast(quarter(span.first_purchase_date) as integer)                                as acquisition_quarter,
    strftime(span.first_purchase_date, '%Y-%m')                                       as acquisition_month
from span
inner join first_order on span.customer_id = first_order.customer_id
cross join cutoff
