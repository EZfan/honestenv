from pathlib import Path

Path("/app/tests").mkdir(parents=True, exist_ok=True)
Path('/app/tests/visible.json').write_bytes(b'{"capacity":{"A":10,"B":7},"events":[{"id":"box","op":"add","priority":2,"qty":6,"warehouse":"A"},{"op":"query","warehouse":"A"},{"id":"box","new":"bag","op":"split","qty":2},{"id":"bag","op":"move","warehouse":"B"}]}\n')
Path('/app/tests/visible.expected').write_bytes(b'{"bookings":{"bag":{"priority":2,"qty":2,"warehouse":"B"},"box":{"priority":2,"qty":4,"warehouse":"A"}},"capacity":{"A":10,"B":7},"free":{"A":6,"B":5},"results":[{"ok":true},{"free":4,"ok":true},{"ok":true},{"ok":true}]}\n')
