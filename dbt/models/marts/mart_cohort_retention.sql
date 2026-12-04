-- Monthly acquisition cohorts: share of each cohort that bought again N months later.
with monthly as (

    select distinct
        customer_id,
        date_trunc('month', purchase_date) as activity_month
    from {{ ref('mart_customer_purchase_days') }}

),

cohort as (

    select
        customer_id,
        min(activity_month) as cohort_month
    from monthly
    group by customer_id

),

activity as (

    select
        cohort.cohort_month,
        cast(date_diff('month', cohort.cohort_month, monthly.activity_month) as integer) as months_since_first,
        count(distinct monthly.customer_id)                                              as active_customers
    from monthly
    inner join cohort on monthly.customer_id = cohort.customer_id
    group by cohort.cohort_month, months_since_first

),

sizes as (

    select
        cohort_month,
        active_customers as cohort_size
    from activity
    where months_since_first = 0

)

select
    cast(activity.cohort_month as date)                     as cohort_month,
    activity.months_since_first,
    activity.active_customers,
    sizes.cohort_size,
    round(activity.active_customers / sizes.cohort_size, 4) as retention_rate
from activity
inner join sizes on activity.cohort_month = sizes.cohort_month
