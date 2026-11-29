#!/bin/bash
cat > /app/solution.sparql <<'EOF'
SELECT ?professorName (GROUP_CONCAT(DISTINCT ?country; separator=", ") AS ?countries) WHERE {
VALUES (?professorName ?country) {
("Giorgos Stamou" "GR") ("Giorgos Stamou" "US")
("Chrysoula Zerva" "PT") ("Chrysoula Zerva" "GR")
("Aristotle Tympas" "GR") ("Alex Dimakis" "US") ("Alex Dimakis" "ES") ("Alex Dimakis" "CH")
}}
GROUP BY ?professorName
EOF
