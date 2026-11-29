SELECT o.id,o.qty*r.rate FROM orders o JOIN rates r ON r.product=o.product ORDER BY o.id;
