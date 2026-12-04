-- BG/NBD inputs must satisfy 0 <= recency <= t and frequency = 0 <=> monetary_value = 0.
select *
from {{ ref('mart_clv_input') }}
where recency < 0
    or recency > t
    or frequency < 0
    or (frequency = 0 and monetary_value <> 0)
    or (frequency > 0 and monetary_value <= 0)
