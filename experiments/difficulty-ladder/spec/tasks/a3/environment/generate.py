from pathlib import Path

Path("/app/tests").mkdir(parents=True, exist_ok=True)
Path('/app/tests/visible.json').write_bytes(b'{"commands":[{"c":"#","h":4,"op":"border","w":5,"x":0,"y":0},{"c":"-","op":"flood","x":2,"y":2},{"c":"X","op":"point","x":2,"y":1}],"height":4,"width":5}\n')
Path('/app/tests/visible.expected').write_bytes(b'{"counts":{"#":14,"-":5,"X":1},"depth":0,"offset":[0,0],"rows":["#####","#-X-#","#---#","#####"]}\n')
