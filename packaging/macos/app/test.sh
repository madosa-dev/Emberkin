#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build
work=$(mktemp -d "$PWD/build/check.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
swiftc -D SERVICE_TEST -target arm64-apple-macos26.0 -enable-bare-slash-regex -import-objc-header Archive.h \
  Archive.swift Bootstrap.swift Service.swift Tests.swift -larchive -o "$work/check"
cd "$work"
python3 - <<'PY'
import io, tarfile
def pack(name, entries):
    with tarfile.open(name,"w:gz") as archive:
        for path, mode, kind, link in entries:
            entry = tarfile.TarInfo(path)
            entry.mode, entry.type, entry.linkname = mode, kind, link
            entry.size = 3 if kind == tarfile.REGTYPE else 0
            archive.addfile(entry, io.BytesIO(b"abc"))
def file(name, mode=0o755): return name, mode, tarfile.REGTYPE, ""
def link(name, dest): return name, 0o777, tarfile.SYMTYPE, dest
pack("runtime-macos-arm64.tar.gz", [file("python/bin/python3.14"), link("python/bin/python3","python3.14"),
                                    file("mysql/bin/mysqld"),file("mysql/lib/x"),link("mysql/bin/x","../lib/x")])
pack("launcher.tar.gz",[file("contrib/eternity-admin/eternity_admin.py",0o644)])
for name, entries in {
    "up": [file("../escape")], "absolute": [file("/escape")], "backslash": [file("..\\escape")],
    "setuid": [file("bad",0o4755)], "writable": [file("bad",0o777)],
    "pipe": [("bad",0o600,tarfile.FIFOTYPE,"")], "duplicate": [file("a"),file("A")],
    "hardlink": [("bad",0o600,tarfile.LNKTYPE,"../x")], "linkup": [link("a","../escape")],
    "absoluteLink": [link("a","/escape")], "cycle": [link("a","b"),link("b","a")],
    "linkParent": [file("x"),link("a","x"),file("a/z")],
}.items(): pack("bad-"+name,entries)
PY
cat > service.py <<'PY'
import fcntl, hmac, json, os, signal, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import TCPServer
run = os.path.join(os.environ["ETERNITY_HOME"], "run")
guard = open(os.path.join(run, "admin.lock"), "a")
try: fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError: sys.exit()
try: time.sleep(float(open(os.path.join(run, "delay")).read()))
except FileNotFoundError: pass
with open(os.path.join(run, "starts"), "a") as f: f.write("x")
token, ident = os.urandom(16).hex(), os.urandom(16).hex()
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        proof = hmac.digest(token.encode(), self.headers["X-Emberkin-Challenge"].encode(), "sha256").hex()
        body = json.dumps({"proof": proof, "service_id": ident}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_POST(self):          # the answer the test wants: a status and the body
        code, _, body = open(os.path.join(run, "quit")).read().partition(" ")
        if code == "0": return
        assert self.path == "/api/l/quit" and self.headers["X-Admin-Token"] == token
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert asked in ({"session": True}, {"session": True, "force": True})
        with open(os.path.join(run, "asked"), "w") as f: json.dump(asked, f, sort_keys=True)
        self.send_response(int(code))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body.encode())
class Server(HTTPServer):
    def server_bind(self):      # as the launcher's: no look-up of the computer's name (half a minute on some Macs)
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]
server = Server(("127.0.0.1", 0), Handler)
signal.signal(signal.SIGHUP, lambda *a: os.execv(sys.executable, [sys.executable] + sys.argv))
path = os.path.join(run, "admin.json")
with open(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
    json.dump({"port": server.server_address[1], "token": token, "pid": os.getpid()}, f)
os.replace(path + ".tmp", path)
server.serve_forever()
PY
PYTHON=$(python3 -c 'import sys; print(sys.executable)') ./check
