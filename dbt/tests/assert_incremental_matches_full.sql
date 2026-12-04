-- The incremental fact table must hold exactly the rows of its full-refresh source:
-- no batch skipped, no batch loaded twice.
with counts as (

    select
        (select count(*) from {{ ref('fct_order_lines') }})                 as incremental_rows,
        (select count(*) from {{ ref('int_sales_lines') }})                 as source_rows,
        (select count(distinct batch_id) from {{ ref('fct_order_lines') }}) as incremental_batches,
        (select count(distinct batch_id) from {{ ref('int_sales_lines') }}) as source_batches

)

select *
from counts
where incremental_rows <> source_rows
    or incremental_batches <> source_batches
