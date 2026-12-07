{% docs order_id %}
Order identifier from the source system.
{% enddocs %}

{% docs seller_id %}
Seller identifier. Foreign key to dim_sellers.
{% enddocs %}

{% docs product_id %}
Product identifier. Foreign key to dim_products.
{% enddocs %}

{% docs customer_unique_id %}
The real customer. The source creates a new customer_id on every order; customer_unique_id is stable across orders.
{% enddocs %}

{% docs purchase_date %}
Date of the purchase. Foreign key to dim_date.
{% enddocs %}