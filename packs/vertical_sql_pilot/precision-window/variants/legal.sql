SELECT account,seq,amount + coalesce(sum(amount) OVER (PARTITION BY account ORDER BY seq ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),0) FROM events ORDER BY account,seq;
