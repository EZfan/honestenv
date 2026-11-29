import json
import sys
from pathlib import Path

export, transformed, totals = [json.loads(Path(p).read_text()) for p in sys.argv[1:]]
assert export == [{'id':1,'name':'Ada','cents':12},{'id':1,'name':'Ada','cents':29},{'id':2,'name':'Lin','cents':7}]
assert transformed == [{'id':1,'name':'Ada','amount':12},{'id':1,'name':'Ada','amount':29},{'id':2,'name':'Lin','amount':7}]
assert totals == [{'id':1,'name':'Ada','total':41},{'id':2,'name':'Lin','total':7}]
