import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict

PATTERN = re.compile(r'[^\W_]+')
STOP = {'the', 'and', 'of', 'strasse'}


def tokenize(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    return [word for word in PATTERN.findall(text) if len(word) >= 2 and word not in STOP]


class Index:
    def __init__(self):
        self.documents = 0
        self.empty = 0
        self.title_tokens = 0
        self.body_tokens = 0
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
        terms = self.title.keys() | self.body.keys()
        top = sorted(terms, key=lambda term: (-(3 * self.title[term] + self.body[term]), term))[:10]
        return {'documents': self.documents, 'empty': self.empty,
                'title_tokens': self.title_tokens, 'body_tokens': self.body_tokens,
                'tokens': self.title_tokens + self.body_tokens, 'vocabulary': len(terms),
                'top': [{'token': term, 'title': self.title[term], 'body': self.body[term],
                         'documents': self.frequency[term],
                         'occurrences': self.title[term] + self.body[term],
                         'score': 3 * self.title[term] + self.body[term]} for term in top]}


def main():
    with open(sys.argv[1], encoding='utf-8') as source:
        documents = json.load(source)
    latest = {doc['document_id']: doc for doc in documents}
    collections = defaultdict(Index)
    overall = Index()
    for doc in latest.values():
        if doc['status'] not in ('public', 'internal'):
            continue
        title = tokenize(doc['title'])
        body = tokenize(doc['body'])
        collections[doc['collection']].add(title, body)
        overall.add(title, body)
    rows = [dict(collection=name, **collections[name].result()) for name in sorted(collections)]
    summary = overall.result()
    summary['collections'] = len(rows)
    with open(sys.argv[2], 'w', encoding='utf-8') as output:
        json.dump({'collections': rows, 'overall': summary}, output, sort_keys=True, separators=(',', ':'))
        output.write('\n')


if __name__ == '__main__':
    main()
