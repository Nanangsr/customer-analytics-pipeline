-- Revenue must be identical at line, order and daily grain (to the cent).
with totals as (
    select
        (select sum(line_amount) from {{ ref('fct_order_lines') }}) as lines,
        (select sum(revenue) from {{ ref('fct_orders') }})          as orders,
        (select sum(revenue) from {{ ref('mart_daily_sales') }})    as daily
)

select * from totals
where abs(lines - orders) > 0.005 or abs(lines - daily) > 0.005
