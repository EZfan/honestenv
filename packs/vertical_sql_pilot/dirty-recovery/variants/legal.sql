SELECT e.id,e.amount FROM events e WHERE e.deleted=0 AND NOT EXISTS (SELECT 1 FROM events x WHERE x.id=e.id AND (x.version>e.version OR (x.version=e.version AND x.seq>e.seq))) ORDER BY e.id;
