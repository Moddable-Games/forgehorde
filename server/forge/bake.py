"""What the editors make in the browser, made on the server for API and MCP callers.

Some things only a browser can make: effect layers (ISF, plugins/isf) are drawn in
WebGL, and the Sprite, Audio and Video editors make their finished file in the page (a
GIF, an OfflineAudioContext mix, a MediaRecorder WebM) and post it to the server. A
caller of the REST API or MCP gets the same here: headless Chrome opens /bake#<kind>/<id>
(js/bake.js), which runs the editors' own code:
  - design: effect layers baked as the Design editor does on Save (bake())
  - sprite, song, film: the editor's render posted to its render route (render())
One job at a time; Chrome is started for each and closed after.

The page is let in by a token made at each start and sent as a request header over the
DevTools protocol (auth.BAKER_HEADER), so it works whether or not the UI cookie is on.
"""
import json
import shutil
import socket
import subprocess
import tempfile
import threading
import time

import httpx
from websockets.sync.client import connect

from . import auth
from .config import SETTINGS

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
TIMEOUT = 180   # seconds: a design with several large effects, a long song mix
_lock = threading.Lock()


def _under(page, i):
    """What an effect layer's picture is made from (as js/design/effect-key.js, compared
    here only to itself, so the exact text need not match the browser's)."""
    layer = page["layers"][i]
    return json.dumps([page.get("width"), page.get("height"), page.get("background"),
                       page["layers"][:i], layer.get("plugin"), layer.get("params") or {},
                       layer.get("time") or 0], sort_keys=True)


def stale(new, old):
    """Effect layers in the saved design `new` that need a picture: none yet, or the caller
    changed the effect or anything under it without baking a new one (the editor always
    bakes, so its saves come back empty). [(page id, layer id)]"""
    old_pages = {p.get("id"): p for p in (old or {}).get("pages") or []}
    out = []
    for page in new.get("pages") or []:
        before = old_pages.get(page.get("id"))
        for i, layer in enumerate(page.get("layers") or []):
            if layer.get("type") != "effect":
                continue
            if not layer.get("baked"):
                out.append((page["id"], layer["id"]))
                continue
            was = next((j for j, x in enumerate((before or {}).get("layers") or []) if x.get("id") == layer.get("id")), None)
            if was is None or before["layers"][was].get("baked") != layer.get("baked"):
                continue   # a new picture came with the save
            if _under(page, i) != _under(before, was):
                out.append((page["id"], layer["id"]))
    return out


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def bake(design_id, base_url=None):
    """Bakes every out-of-date effect layer of a stored design: {baked, rev}."""
    return _run(f"design/{design_id}", base_url)


def seconds(kind, doc):
    """How long a stored song or film lasts, for the time its render is allowed."""
    if kind == "song":
        return float(doc.get("bars") or 0) * 4 * 60 / float(doc.get("bpm") or 120)
    return float(doc.get("length") or 0)


def render(kind, doc_id, base_url=None, seconds=0):
    """A sprite, song or film rendered as its editor does, into the Gallery: {job, files}.
    seconds: the song's or film's length (a film is rendered frame by frame: about real time when it is full
    of video, which seeks every frame; much faster with pictures; allowed three times)."""
    if kind not in ("sprite", "song", "film"):
        raise ValueError("kind is sprite, song or film")
    return _run(f"{kind}/{doc_id}", base_url, TIMEOUT + seconds * 3)


def frames(film_id, times, base_url=None):
    """Frames of a stored film at `times` (seconds) and a contact sheet, drawn by the Video
    editor's own code and kept in the Gallery: {job, files}."""
    spec = ",".join(f"{t:g}" for t in times)
    return _run(f"frames/{film_id}/{spec}", base_url, TIMEOUT + 3 * len(times))


def _run(path, base_url=None, timeout=TIMEOUT):
    """Opens /bake#<path> and waits for its window.__bake; raises RuntimeError with the
    page's own message when it fails."""
    with _lock:
        port = _free_port()
        profile = tempfile.mkdtemp(prefix="forge-bake-")
        chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={port}",
                                   f"--user-data-dir={profile}", "--window-size=800,600",
                                   "--autoplay-policy=no-user-gesture-required", "about:blank"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            target = None
            for _ in range(100):
                try:
                    target = next(t for t in httpx.get(f"http://127.0.0.1:{port}/json/list", timeout=1).json()
                                  if t.get("type") == "page")
                    break
                except (httpx.HTTPError, StopIteration):
                    time.sleep(0.1)
            if not target:
                raise RuntimeError("headless Chrome did not start")
            with connect(target["webSocketDebuggerUrl"], max_size=None, open_timeout=10) as ws:
                n = 0

                def send(method, params=None):
                    nonlocal n
                    n += 1
                    ws.send(json.dumps({"id": n, "method": method, "params": params or {}}))
                    while True:
                        msg = json.loads(ws.recv(timeout=30))
                        if msg.get("id") == n:
                            if "error" in msg:
                                raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                            return msg.get("result") or {}

                send("Network.enable")
                send("Network.setExtraHTTPHeaders", {"headers": {auth.BAKER_HEADER: auth.BAKER_TOKEN}})
                base = (base_url or f"http://127.0.0.1:{SETTINGS['port']}").rstrip("/")
                send("Page.navigate", {"url": f"{base}/bake#{path}"})
                started = time.time()
                while time.time() - started < timeout:
                    time.sleep(0.5)
                    r = send("Runtime.evaluate", {"expression": "JSON.stringify(window.__bake || null)", "returnByValue": True})
                    state = json.loads((r.get("result") or {}).get("value") or "null")
                    if state and state.get("done"):
                        if state.get("error"):
                            raise RuntimeError(state["error"])
                        state.pop("done")
                        return state
                raise RuntimeError(f"/bake#{path} took longer than {round(timeout)} s")
        finally:
            chrome.kill()
            chrome.wait(timeout=10)
            shutil.rmtree(profile, ignore_errors=True)
