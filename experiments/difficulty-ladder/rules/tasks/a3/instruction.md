# Compute warehouse order charges

Read /app/orders.json, an array of objects with id, region (north or south), customer (member or guest), channel (store or web), plan (basic or premium), subtotal (nonnegative integer cents), fragile (boolean), voucher (none, fixed, or rate), and return (boolean). Each id is unique. Compute charges for every order in this order; evaluate rule 4 before applying the voucher in rule 3:

1. Start with subtotal. Reduce it by 10% for premium plans, rounded down to whole cents for the discount; basic has no plan discount.
2. For web members, subtract an additional 150 cents after the plan discount, flooring the resulting amount at zero.
3. A fixed voucher deducts 250 cents, or a rate voucher deducts 20% of the current discounted amount (round the discount down). A none voucher deducts zero. Floor the amount at zero.
4. A voucher is ineligible if subtotal is below 700 cents, except that a premium member may use it regardless of subtotal.
5. Shipping is 300 cents in north and 450 in south, waived if the amount after discounts is at least 1200 cents or the order is store channel.
6. Add 180 cents for fragile goods, even when shipping is waived, except store orders have no fragile fee.
7. Tax applies to the discounted amount plus shipping and fragile fee. North tax is 5%, south tax is 9%; round to nearest cent, with halves rounded up.
8. For return orders, negate the discounted amount and its tax component only. Shipping, fragile fee and their tax remain positive. Compute the tax component to negate by separately rounding tax on the discounted amount using rule 7. Equivalently, subtract twice the discounted amount plus twice its separately rounded tax from the otherwise computed total.
9. For member web non-return orders only, cap the final total at the original subtotal plus 100 cents.

Write /app/charges.json as a JSON object mapping decimal id strings to final integer cents, keys ordered by numeric id, no whitespace or trailing newline. Do not modify inputs.
