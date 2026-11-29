SELECT s.user, (SELECT sum(t.score) FROM scores AS t WHERE t.user=s.user) AS total
FROM scores AS s GROUP BY s.user ORDER BY total DESC,s.user LIMIT 3;
