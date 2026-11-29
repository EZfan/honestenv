SELECT o.id,o.qty*r.rate FROM orders o JOIN rates r ON r.product=o.product AND r.day=(SELECT max(day) FROM rates WHERE product=o.product AND day<=o.day) ORDER BY o.id;
