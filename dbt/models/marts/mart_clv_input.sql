-- Customer summary in the BG/NBD convention, as of the replay cutoff:
--   frequency      = number of repeat purchase days (first purchase not counted)
--   recency        = days between first and last purchase day
--   t              = days between first purchase day and the cutoff
--   monetary_value = mean revenue of repeat purchase days (0 when frequency = 0)
with days as (

    select * from {{ ref('mart_customer_purchase_days') }}

),

cutoff as (

    select max(purchase_date) as as_of_date from days

),

ranked as (

    select
        days.*,
        row_number() over (partition by customer_id order by purchase_date) as day_number
    from days

)

select
    customer_id,
    any_value(cutoff.as_of_date)                                                        as as_of_date,
    min(purchase_date)                                                                  as first_purchase_date,
    max(purchase_date)                                                                  as last_purchase_date,
    cast(count(*) - 1 as integer)                                                       as frequency,
    cast(date_diff('day', min(purchase_date), max(purchase_date)) as integer)           as recency,
    cast(date_diff('day', min(purchase_date), any_value(cutoff.as_of_date)) as integer) as t,
    cast(coalesce(avg(revenue) filter (where day_number > 1), 0) as double)             as monetary_value
from ranked
cross join cutoff
group by customer_id
