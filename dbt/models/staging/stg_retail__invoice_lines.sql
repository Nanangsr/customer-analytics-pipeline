-- One row per raw invoice line, typed and flagged. Exact duplicate lines
-- (same invoice, product, quantity, price, time and customer) are kept only once.
with source as (

    select * from {{ source('landing', 'invoice_lines') }}

),

typed as (

    select
        source_row,
        trim(invoice)                  as invoice_id,
        upper(trim(stockcode))         as stock_code,
        nullif(trim(description), '')  as description,
        cast(quantity as integer)      as quantity,
        cast(price as decimal(12, 2))  as unit_price,
        cast(invoicedate as timestamp) as invoiced_at,
        cast(invoicedate as date)      as invoice_date,
        cast(customerid as integer)    as customer_id,
        trim(country)                  as country,
        cast(_batch_id as integer)     as batch_id,
        cast(_loaded_at as timestamp)  as loaded_at
    from source

),

flagged as (

    select
        typed.*,
        cast(quantity * unit_price as decimal(14, 2)) as line_amount,
        starts_with(invoice_id, 'C')                  as is_cancellation,
        starts_with(invoice_id, 'A')                  as is_accounting_adjustment,
        (
            stock_code in (select upper(stock_code) from {{ ref('non_product_stock_codes') }})
            or stock_code like 'GIFT\_%' escape '\'
        )                                             as is_non_product,
        row_number() over (
            partition by invoice_id, stock_code, description, quantity, unit_price, invoiced_at, customer_id
            order by source_row
        )                                             as duplicate_rank
    from typed

)

select * exclude (duplicate_rank)
from flagged
where duplicate_rank = 1
