-- Current view of each registered customer, with lifetime totals and SCD2 history count.
with current_version as (

    select
        customer_id,
        country,
        dbt_valid_from as country_valid_from
    from {{ ref('snap_customers') }}
    where dbt_valid_to is null

),

versions as (

    select
        customer_id,
        count(*) as n_country_versions
    from {{ ref('snap_customers') }}
    group by customer_id

),

orders as (

    select
        customer_id,
        min(invoice_date)                    as first_purchase_date,
        max(invoice_date)                    as last_purchase_date,
        count(*)                             as n_orders,
        cast(sum(revenue) as decimal(14, 2)) as lifetime_revenue
    from {{ ref('fct_orders') }}
    where customer_id is not null
    group by customer_id

),

returns as (

    select
        customer_id,
        cast(sum(amount_returned) as decimal(14, 2)) as lifetime_returns
    from {{ ref('fct_returns') }}
    group by customer_id

)

select
    orders.customer_id,
    current_version.country,
    current_version.country_valid_from,
    versions.n_country_versions,
    orders.first_purchase_date,
    orders.last_purchase_date,
    orders.n_orders,
    orders.lifetime_revenue,
    coalesce(returns.lifetime_returns, 0) as lifetime_returns
from orders
inner join current_version on orders.customer_id = current_version.customer_id
inner join versions on orders.customer_id = versions.customer_id
left join returns on orders.customer_id = returns.customer_id
