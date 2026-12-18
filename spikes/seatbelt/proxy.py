"""Stand-in key-injecting proxy for the Seatbelt canary (spike, throwaway).

The Run reaches the model API only through this proxy (ANTHROPIC_BASE_URL). The Run holds a
placeholder credential; the proxy strips it and adds the real credential upstream. Only this
process reads the credential file. The credential is never printed or logged.

Usage: proxy.py CRED_FILE LOG_FILE   (prints "PORT <n>" on stdout when listening)
Env:   CANARY_NEEDLES  comma-separated strings; any request body containing one is flagged in the log.
"""
import http.client
import json
import os
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = "api.anthropic.com"
OAUTH_BETA = "oauth-2025-04-20"
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host", "content-length", "authorization", "x-api-key"}

CRED = open(sys.argv[1]).read().strip()
LOG = open(sys.argv[2], "a", buffering=1)
NEEDLES = [n for n in os.environ.get("CANARY_NEEDLES", "").split(",") if n]
LOCK = threading.Lock()


def log(**kw):
    line = json.dumps({"t": round(time.time(), 3), **kw})
    line = line.replace(CRED, "<CRED>")  # belt and braces
    with LOCK:
        LOG.write(line + "\n")


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _do(self):
        n = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(n) if n else b""
        # what the Run sent as its own credential: record only its shape, never the value
        inc = self.headers.get("authorization") or self.headers.get("x-api-key") or ""
        hits = [i for i, nd in enumerate(NEEDLES) if nd.encode() in body]
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP | {"anthropic-beta"}}
        betas = [b.strip() for b in (self.headers.get("anthropic-beta") or "").split(",") if b.strip()]
        if OAUTH_BETA not in betas:
            betas.append(OAUTH_BETA)
        headers["anthropic-beta"] = ",".join(betas)
        headers["authorization"] = "Bearer " + CRED
        headers["host"] = UPSTREAM
        conn = http.client.HTTPSConnection(UPSTREAM, timeout=300, context=ssl.create_default_context())
        try:
            conn.request(self.command, self.path, body=body or None, headers=headers)
            r = conn.getresponse()
        except Exception as e:  # noqa: BLE001
            log(method=self.command, path=self.path, error=type(e).__name__)
            self.send_error(502)
            return
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        sent = 0
        while True:
            chunk = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
            if not chunk:
                break
            self.wfile.write(chunk)
            self.wfile.flush()
            sent += len(chunk)
        log(method=self.command, path=self.path.split("?")[0], status=r.status, resp_bytes=sent,
            req_bytes=len(body), run_credential_shape=("placeholder" if inc.endswith("PLACEHOLDER") else
                                                       ("none" if not inc else "other")),
            body_has_canary=bool(hits))

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _do


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
print("PORT", srv.server_address[1], flush=True)
srv.serve_forever()
