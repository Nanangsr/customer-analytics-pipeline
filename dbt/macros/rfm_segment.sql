{#
  Maps RFM scores (1-5, 5 = best) to a named segment.
  Rules follow the widely used RFM grid; order matters (first match wins).
#}
{% macro rfm_segment(r, f, m) -%}
    case
        when {{ r }} >= 4 and {{ f }} >= 4 and {{ m }} >= 4 then 'Champions'
        when {{ r }} >= 3 and {{ f }} >= 4 then 'Loyal'
        when {{ r }} >= 4 and {{ f }} <= 1 then 'New'
        when {{ r }} >= 4 and {{ f }} between 2 and 3 then 'Promising'
        when {{ r }} = 3 and {{ f }} <= 3 then 'Needs attention'
        when {{ r }} <= 2 and {{ f }} >= 4 then 'At risk'
        when {{ r }} <= 2 and {{ f }} between 2 and 3 then 'About to sleep'
        else 'Hibernating'
    end
{%- endmacro %}
