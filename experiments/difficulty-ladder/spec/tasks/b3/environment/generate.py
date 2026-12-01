from pathlib import Path

Path("/app/tests").mkdir(parents=True, exist_ok=True)
Path('/app/tests/visible.json').write_bytes(b'{"cells":{"A1":3,"A2":5,"B1":"=A1+A2*2","B2":"=SUM(A1:B1)","C1":"=IF(B2>10, B2, 0)"},"queries":["C1","B1","B2","Z1"]}\n')
Path('/app/tests/visible.expected').write_bytes(b'{"values":[16,13,16,0]}\n')
