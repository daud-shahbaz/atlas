"""ATLAS local server. Launch with python main.py."""
import argparse
from dataclasses import asdict
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from urllib.parse import urlparse
import webbrowser

from atlas.core import compare_search
from atlas.optimize import Objective, compare_optimization, exact_reference
from atlas.regression import train
from atlas.simulation import Simulation
from upgrades.what_if import alternatives

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "application/javascript")}
LOCK = threading.Lock()
SIM = Simulation()


@lru_cache(maxsize=1)
def model():
    return train()


def compare(sim):
    w, start = sim.w, sim.robot.position
    # A finished mission would give five meaningless zero-length searches.
    replay = sim.status == "complete"
    packages = w.packages if replay else sim.pending
    goal = next(iter(packages.values())) if replay else (sim.target or w.dock)
    obj = Objective.from_warehouse(w, start, packages)
    return dict(search=compare_search(w,start,goal),
                optimization=compare_optimization(obj,sim.seed),
                exact_cost=exact_reference(obj), start=start, goal=goal,
                scenario=sim.scenario, packages=len(packages), replay=replay,
                tick=sim.robot.ticks, model=model())


def dispatch(path, data):
    """Called only under LOCK. Only the explicit reset route replaces the mission."""
    global SIM
    if path == "/api/config":
        SIM.configure(**data)
    elif path == "/api/reset":
        cfg = SIM.config.updated(data, resetting=True)
        SIM = Simulation(**asdict(cfg), custom=SIM.custom)
    elif path == "/api/obstacle":
        if set(data) != {"x","y"} or any(type(v) is not int for v in data.values()):
            raise ValueError("Expected integer x and y.")
        SIM.toggle_obstacle((data["x"],data["y"]))
    elif data:
        raise ValueError("Expected an empty object.")
    elif path == "/api/step":
        SIM.step()
    elif path == "/api/compare":
        return compare(SIM)
    elif path == "/api/forecast":
        return dict(rows=alternatives(SIM), tick=SIM.robot.ticks, optimizer=SIM.optimizer,
                    scenario=SIM.scenario)
    else:
        raise ValueError("Unknown operation.")
    return SIM.state()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_bytes(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):
            pass

    def json(self, obj, status=200):
        self.send_bytes(json.dumps(obj,allow_nan=False).encode(),"application/json; charset=utf-8",status)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/api/state","/api/model"):
            with LOCK:
                self.json(SIM.state() if path == "/api/state" else model())
        elif path in ASSETS:
            name, mime = ASSETS[path]
            self.send_bytes((WEB/name).read_bytes(), mime+"; charset=utf-8")
        elif path == "/favicon.ico":
            self.send_bytes(b"","image/x-icon",204)
        else:
            self.json({"error":"Not found"},404)

    def do_POST(self):
        try:
            if self.headers.get_content_type() != "application/json":
                raise ValueError("JSON content required.")
            size = int(self.headers.get("Content-Length","0"))
            if not 0 < size <= 8192:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data,dict):
                raise ValueError("Expected a JSON object.")
            with LOCK:
                payload = json.dumps(dispatch(self.path,data), allow_nan=False).encode()
            self.send_bytes(payload,"application/json; charset=utf-8")
        except (ValueError,TypeError,OverflowError,RecursionError) as e:
            self.json({"error":str(e)},400)


def main():
    global SIM
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--layout",help="Start with a saved JSON warehouse")
    args = parser.parse_args()
    if args.layout:
        from upgrades.layouts import load
        SIM = Simulation("custom",custom=load(args.layout))
    server = ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"ATLAS running at {url} — Ctrl+C to stop.",flush=True)
    if not args.no_browser:
        threading.Timer(.4,lambda:webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("ATLAS stopped.")
    finally:
        server.server_close()


if __name__=="__main__":
    main()
