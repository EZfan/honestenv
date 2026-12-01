import json
import re
import sys
import unicodedata
from collections import Counter

PATTERN = re.compile(r"[^\W_]+")
STOP = {"the", "and", "of", "strasse"}


def tokenize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return [word for word in PATTERN.findall(text) if len(word) >= 2 and word not in STOP]


class Index:
    def __init__(self):
        self.documents = self.empty = self.title_tokens = self.body_tokens = 0
        self.title = Counter()
        self.body = Counter()
        self.frequency = Counter()

    def add(self, title, body):
        self.documents += 1
        self.empty += not (title or body)
        self.title_tokens += len(title)
        self.body_tokens += len(body)
        self.title.update(title)
        self.body.update(body)
        self.frequency.update(set(title) | set(body))

    def result(self):
        rows = []
        for token in self.frequency:
            title, body = self.title[token], self.body[token]
            rows.append({"token": token, "title": title, "body": body,
                         "documents": self.frequency[token], "occurrences": title + body,
                         "score": 3 * title + body})
        rows.sort(key=lambda row: (-row["score"], row["token"]))
        return {"documents": self.documents, "empty": self.empty,
                "title_tokens": self.title_tokens, "body_tokens": self.body_tokens,
                "tokens": self.title_tokens + self.body_tokens,
                "vocabulary": len(self.frequency), "top": rows[:10]}


def index(records):
    latest = {record["document_id"]: record for record in records}
    collections = {}
    overall = Index()
    for record in latest.values():
        if record["status"] not in ("public", "internal"):
            continue
        title, body = tokenize(record["title"]), tokenize(record["body"])
        name = record["collection"]
        if name not in collections:
            collections[name] = Index()
        collections[name].add(title, body)
        overall.add(title, body)
    return {"collections": [{"collection": name, **collections[name].result()}
                            for name in sorted(collections)],
            "overall": {**overall.result(), "collections": len(collections)}}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: program.py INPUT OUTPUT")
    with open(sys.argv[1], encoding="utf-8") as source:
        result = index(json.load(source))
    with open(sys.argv[2], "w", encoding="utf-8") as output:
        json.dump(result, output, sort_keys=True, separators=(",", ":"))
        output.write("\n")
