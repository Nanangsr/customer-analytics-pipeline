-- RFM scores (1-5, 5 = best) and segment per registered customer, as of the replay cutoff.
with orders as (

    select * from {{ ref('fct_orders') }}
    where customer_id is not null

),

cutoff as (

    select max(invoice_date) as as_of_date from orders

),

base as (

    select
        customer_id,
        any_value(cutoff.as_of_date)                                                       as as_of_date,
        cast(date_diff('day', max(invoice_date), any_value(cutoff.as_of_date)) as integer) as recency_days,
        cast(count(*) as integer)                                                          as frequency_orders,
        cast(sum(revenue) as decimal(14, 2))                                               as monetary_total
    from orders
    cross join cutoff
    group by customer_id

),

scored as (

    select
        base.*,
        cast(ntile(5) over (order by recency_days desc, customer_id asc) as integer) as r_score,
        cast(ntile(5) over (order by frequency_orders, customer_id) as integer)      as f_score,
        cast(ntile(5) over (order by monetary_total, customer_id) as integer)        as m_score
    from base

)

select
    *,
    {{ rfm_segment('r_score', 'f_score', 'm_score') }} as rfm_segment
from scored
