{% docs otif_rule %}
**OTIF (On Time In Full)**: share of finalized orders delivered on time and in full.

| Term | Rule | Why |
|---|---|---|
| Finalized | Status delivered, canceled or unavailable | Orders in transit are left out of the denominator, so a seller still within the deadline is not punished |
| On time | Delivered by the end of the promised day (date, not time) | The customer is promised a day, not an hour |
| In full | Status delivered with a delivery date | Olist has no ordered x delivered quantity; this is a proxy |
| OTIF | On time and in full | Canceled and unavailable count as failures |
| Reference month | Month of the promised delivery date | Measures the promises that fell due in the period |
{% enddocs %}

{% docs is_finalized %}
True when the order has an outcome: delivered, canceled or unavailable. Orders in transit are false and stay out of the OTIF denominator.
{% enddocs %}

{% docs is_on_time %}
True when the order was delivered by the end of the promised day (date comparison, not time). False when not delivered.
{% enddocs %}

{% docs is_in_full %}
True when the status is delivered and there is a delivery date. Proxy: Olist has no ordered x delivered quantity.
{% enddocs %}

{% docs is_otif %}
True when the order is on time and in full. Canceled and unavailable orders are false.
{% enddocs %}