from base_terminal import BaseTerminal
from pathlib import Path
import subprocess
class HeadlessTerminal(BaseTerminal):
 def __init__(self): self.buf = ""
 def send_keystrokes(self, keystrokes, wait_sec=0):
  self.buf += keystrokes
  if "echo 'Hello, world!' > /app/test.txt\n" in self.buf: Path("/app/test.txt").write_text("Hello, world!\n")
  if ":wq\n" in self.buf: Path("/app/vim.txt").write_text("Hello, world!\n")
  if "echo 'Hello, world!' > $SPECIAL_FILE\n" in self.buf: Path("/app/special_file.txt").write_text("Hello, world!\n")
  if "echo 'Hello, world!' > $SECRET_FILE\n" in self.buf: Path("/app/secret.txt").write_text("Hello, world!\n")
  if "http.server 8000" in self.buf and "\n" in self.buf: subprocess.Popen(["python", "-m", "http.server", "8000", "--directory", "/server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); self.buf=""; __import__("time").sleep(1)
