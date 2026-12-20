"""The engineer's screen: one local web page that shows the mic is on, and GPT's warnings.

Python's own web server, so there is nothing to install. The page asks for news twice a
second. It shows only the microphone, both cameras, warnings and joint checks with their pictures.

    screen = Screen()            serves the page and opens it in the browser
    screen.mic(True, "lower")    the mic is on, and what it heard last
    screen.warn("text", jpeg)    a warning for the engineer, with a camera picture or None
    screen.live(jpeg, "wrist")   a camera's newest picture: "bench" (top-down) or "wrist"
    screen.check("fail", "A bridge between pins 3 and 4.", jpeg)    a joint check's result
"""

import json
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8765  # another free port is used when this one is taken
KEEP = 20  # the newest warnings kept on the page

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Project X</title>
<style>
  body { margin: 0; font: 20px/1.4 -apple-system, system-ui, sans-serif;
         background: #111; color: #eee; }
  #mic { display: flex; align-items: center; gap: 16px; padding: 18px 24px;
         background: #1b1b1b; border-bottom: 1px solid #333; }
  #dot { width: 22px; height: 22px; border-radius: 50%; background: #555; flex: none; }
  #dot.on { background: #2ecc71; animation: pulse 1.6s infinite; }
  #dot.off { background: #e74c3c; }
  @keyframes pulse { 50% { box-shadow: 0 0 0 10px rgba(46, 204, 113, 0); }
                     0% { box-shadow: 0 0 0 0 rgba(46, 204, 113, .6); } }
  #state { font-weight: 600; }
  #heard { color: #999; margin-left: auto; }
  #views { display: flex; gap: 16px; margin: 24px 24px 0; }
  #views figure { flex: 1; margin: 0; min-width: 0; }
  #views img { display: block; width: 100%; max-height: 45vh; object-fit: contain;
               background: #000; border-radius: 8px; }
  #views img:not([src]) { visibility: hidden; }
  #views figcaption { color: #999; font-size: 15px; margin-top: 6px; }
  #feedback { margin: 24px; min-height: 60vh; padding: 16px 20px; background: #000;
              border: 1px solid #333; border-radius: 8px; }
  #feedback:empty::before { content: "No warnings."; color: #666; }
  .warning { padding: 12px 0; border-bottom: 1px solid #222; }
  .warning:first-child { font-size: 26px; color: #ffcc66; }
  .badge { font-weight: 700; margin-right: 10px; padding: 2px 10px; border-radius: 6px;
           color: #111; font-size: .8em; }
  .k-pass .badge { background: #2ecc71; } .k-pass:first-child { color: #b8f5cf; }
  .k-warn .badge { background: #f1c40f; }
  .k-fail .badge { background: #e74c3c; color: #fff; } .k-fail:first-child { color: #ffb3aa; }
  .k-unclear .badge { background: #95a5a6; } .k-unclear:first-child { color: #ddd; }
  .time { color: #777; font-size: 15px; margin-right: 10px; }
  .warning img { display: block; max-width: min(640px, 100%); margin-top: 10px;
                 border-radius: 6px; }
</style></head>
<body>
  <div id="mic"><div id="dot"></div><span id="state">Starting</span>
    <span id="heard"></span></div>
  <div id="views">
    <figure><img id="live-wrist" alt=""><figcaption>The arm's camera</figcaption></figure>
    <figure><img id="live-bench" alt=""><figcaption>Top-down camera</figcaption></figure>
  </div>
  <div id="feedback"></div>
<script>
  let shown = -1;
  async function update() {
    try {
      const news = await (await fetch("/state")).json();
      document.getElementById("dot").className = news.mic_on ? "on" : "off";
      document.getElementById("state").textContent = news.mic_text;
      document.getElementById("heard").textContent =
        news.heard ? "Heard: \\u201c" + news.heard + "\\u201d" : "";
      for (const [name, count] of Object.entries(news.live)) {
        const next = new Image();
        next.onload = () => { document.getElementById("live-" + name).src = next.src; };
        next.src = "/live/" + name + ".jpg?" + count;
      }
      if (news.count !== shown) {
        shown = news.count;
        const box = document.getElementById("feedback");
        box.replaceChildren(...news.warnings.map(w => {
          const row = document.createElement("div");
          row.className = "warning k-" + w.kind;
          const at = document.createElement("span");
          at.className = "time"; at.textContent = w.time;
          row.append(at);
          if (w.kind !== "warning") {
            const badge = document.createElement("span");
            badge.className = "badge"; badge.textContent = w.kind.toUpperCase();
            row.append(badge);
          }
          row.append(w.text);
          if (w.picture !== null) {
            const img = document.createElement("img");
            img.src = "/picture/" + w.picture;
            row.append(img);
          }
          return row;
        }));
      }
    } catch (e) {
      document.getElementById("dot").className = "off";
      document.getElementById("state").textContent = "The app has stopped";
    }
  }
  update(); setInterval(update, 500);
</script></body></html>
"""


class Screen:
    def __init__(self, open_browser: bool = True):
        self.lock = threading.Lock()
        self.mic_on, self.mic_text, self.heard = False, "Mic off", ""
        self.warnings: list[dict] = []  # newest first
        self.pictures: dict[int, bytes] = {}
        self.count = 0
        self.live_jpegs: dict[str, bytes] = {}  # camera -> its newest picture
        self.live_counts: dict[str, int] = {}  # tells the page a newer picture is there
        screen = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                if self.path == "/":
                    self._send(PAGE.encode(), "text/html; charset=utf-8")
                elif self.path == "/state":
                    self._send(json.dumps(screen._state()).encode(), "application/json")
                elif self.path.startswith("/live/"):
                    name = self.path.removeprefix("/live/").split(".")[0]
                    with screen.lock:
                        jpeg = screen.live_jpegs.get(name)
                    if jpeg is None:
                        self.send_error(404)
                    else:
                        self._send(jpeg, "image/jpeg")
                elif self.path.startswith("/picture/"):
                    number = self.path.split("/")[-1]
                    with screen.lock:
                        jpeg = screen.pictures.get(int(number)) if number.isdigit() else None
                    if jpeg is None:
                        self.send_error(404)
                    else:
                        self._send(jpeg, "image/jpeg")
                else:
                    self.send_error(404)

            def _send(self, body: bytes, kind: str) -> None:
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_) -> None:
                pass  # keep the terminal for the arm

        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        except OSError:
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        if open_browser:
            webbrowser.open(self.url)

    def mic(self, on: bool, text: str, heard: str | None = None) -> None:
        with self.lock:
            self.mic_on, self.mic_text = on, text
            if heard is not None:
                self.heard = heard

    def check(self, verdict: str, sentence: str, picture: bytes | None = None) -> None:
        """A joint check's result: verdict is pass, warn, fail or unclear."""
        self.warn(sentence, picture, kind=verdict)

    def warn(self, text: str, picture: bytes | None = None, kind: str = "warning") -> None:
        with self.lock:
            self.count += 1
            if picture:
                self.pictures[self.count] = picture
            self.warnings.insert(
                0,
                {
                    "time": time.strftime("%H:%M:%S"),
                    "text": text,
                    "kind": kind,
                    "picture": self.count if picture else None,
                },
            )
            for old in self.warnings[KEEP:]:
                self.pictures.pop(old["picture"], None)
            del self.warnings[KEEP:]

    def live(self, jpeg: bytes, name: str = "bench") -> None:
        with self.lock:
            self.live_jpegs[name] = jpeg
            self.live_counts[name] = self.live_counts.get(name, 0) + 1

    def close(self) -> None:
        self.server.shutdown()

    def _state(self) -> dict:
        with self.lock:
            return {
                "mic_on": self.mic_on,
                "mic_text": self.mic_text,
                "heard": self.heard,
                "warnings": list(self.warnings),
                "count": self.count,
                "live": dict(self.live_counts),
            }
