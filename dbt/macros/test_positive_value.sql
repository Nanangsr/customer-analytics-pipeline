{# Generic test: every non-null value must be strictly positive. Written in-house to avoid extra packages. #}
{% test positive_value(model, column_name) %}
select {{ column_name }}
from {{ model }}
where {{ column_name }} <= 0
{% endtest %}
