-- Current country per registered customer and the time it became current.
-- `country_since` drives the timestamp-strategy snapshot, so a new SCD2 version
-- appears only when a customer starts buying from a different country.
with sales as (

    select
        customer_id,
        country,
        invoiced_at,
        source_row
    from {{ ref('int_sales_lines') }}
    where customer_id is not null

),

latest as (

    select
        customer_id,
        arg_max(country, struct_pack(t := invoiced_at, r := source_row)) as country
    from sales
    group by customer_id

),

last_other_country as (

    select
        sales.customer_id,
        max(sales.invoiced_at) as last_other_at
    from sales
    inner join latest on sales.customer_id = latest.customer_id
    where sales.country <> latest.country
    group by sales.customer_id

)

select
    latest.customer_id,
    latest.country,
    min(sales.invoiced_at) as country_since
from latest
inner join sales
    on latest.customer_id = sales.customer_id
        and latest.country = sales.country
left join last_other_country as lo on latest.customer_id = lo.customer_id
where lo.last_other_at is null or sales.invoiced_at > lo.last_other_at
group by latest.customer_id, latest.country
