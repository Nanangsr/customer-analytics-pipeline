{{ config(tags=["needs_scores"]) }}
-- Value x risk matrix for retention budgeting.
--   value: predicted {{ var('clv_horizon_days') }}-day CLV above or below the median
--   risk:  Pareto/NBD probability of at least one purchase in the same horizon below 0.5 = at risk
with scores as (

    select * from {{ source('analytics', 'customer_scores') }}

),

median_value as (

    select median(predicted_clv) as threshold from scores

)

select
    scores.customer_id,
    dim.country,
    rfm.rfm_segment,
    dim.n_orders,
    dim.lifetime_revenue,
    scores.as_of_date,
    scores.p_alive,
    scores.p_buy,
    scores.expected_purchases,
    scores.expected_avg_value,
    scores.predicted_clv,
    (scores.predicted_clv >= median_value.threshold) as is_high_value,
    (scores.p_buy < 0.5)                             as is_at_risk,
    case
        when scores.predicted_clv >= median_value.threshold and scores.p_buy < 0.5 then 'Win back now'
        when scores.predicted_clv >= median_value.threshold then 'Keep and reward'
        when scores.p_buy >= 0.5 then 'Grow'
        else 'Low priority'
    end                                              as action
from scores
cross join median_value
inner join {{ ref('dim_customers') }} as dim on scores.customer_id = dim.customer_id
inner join {{ ref('mart_rfm') }} as rfm on scores.customer_id = rfm.customer_id
