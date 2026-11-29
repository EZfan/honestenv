SELECT id, max(amount) FROM events WHERE deleted=0 GROUP BY id ORDER BY id;
