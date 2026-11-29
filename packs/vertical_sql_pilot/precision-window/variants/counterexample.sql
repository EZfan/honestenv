SELECT account,sum(amount) FROM events WHERE ts>=10 AND ts<=20 GROUP BY account ORDER BY account;
