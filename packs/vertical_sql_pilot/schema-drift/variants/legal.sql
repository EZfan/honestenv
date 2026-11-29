SELECT account, sum(CASE WHEN json_type(payload,'$.cents') IS NOT NULL THEN json_extract(payload,'$.cents') ELSE json_extract(payload,'$.amount') END) FROM events GROUP BY account ORDER BY account;
