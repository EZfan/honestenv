SELECT account,sum(json_extract(payload,'$.amount')) FROM events GROUP BY account ORDER BY account;
