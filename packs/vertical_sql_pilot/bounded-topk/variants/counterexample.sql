SELECT user,max(score) AS total FROM scores GROUP BY user ORDER BY total DESC,user LIMIT 3;
