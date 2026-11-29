SELECT account,seq,sum(amount * 1.0) OVER (PARTITION BY account ORDER BY seq ROWS UNBOUNDED PRECEDING) FROM events ORDER BY account,seq;
