"""Loopback HTTP interface for read-only inspection of the canonical dataset."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from scripts.benchmarks.explorer.dataset import Dataset, REPO_ROOT
from scripts.benchmarks.explorer.live import LiveExplorer, LiveUnavailable

HOST = "127.0.0.1"
STATIC_ROOT = Path(__file__).resolve().parent / "static"
STATIC = {
  "/": ("index.html", "text/html; charset=utf-8"),
  "/styles.css": ("styles.css", "text/css; charset=utf-8"),
  "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}



def _sha256(stream) -> str:
  """SHA-256 of an open binary stream, read in chunks (hashlib.file_digest needs Python 3.11; the repository supports 3.10)."""
  digest = hashlib.sha256()
  for chunk in iter(lambda: stream.read(1 << 20), b""):
    digest.update(chunk)
  return digest.hexdigest()

class ExplorerHandler(BaseHTTPRequestHandler):
  dataset: Dataset
  live: LiveExplorer

  def _local_host(self):
    return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",
                                        f"localhost:{self.server.server_port}"}

  def do_HEAD(self):
    self.do_GET()

  def do_GET(self):
    if not self._local_host():
      self._json({"error": "Use the printed loopback address."}, 403)
      return
    path = urlsplit(self.path).path
    pieces = path.split("/")
    try:
      if path in STATIC:
        name, mime = STATIC[path]
        self._send((STATIC_ROOT / name).read_bytes(), mime)
      elif path == "/getting-started.md":
        self._send((REPO_ROOT / "docs" / "getting-started.md").read_bytes(), "text/plain; charset=utf-8")
      elif path == "/api/cases":
        self._json({"cases": self.dataset.catalogue(), "applications": self.dataset.applications})
      elif path == "/api/coverage":
        self._json({"statistics": self.dataset.statistics, "release": {
          k: self.dataset.manifest[k] for k in ("release_version", "schema_version")
        }})
      elif len(pieces) == 4 and pieces[1:3] == ["api", "cases"]:
        self._json(self.dataset.detail(unquote(pieces[3])))
      elif len(pieces) == 5 and pieces[1:3] == ["api", "evidence"]:
        self._evidence(unquote(pieces[3]), pieces[4])
      elif path == "/api/live":
        self._json(self.live.status())
      elif len(pieces) == 4 and pieces[1:3] == ["api", "live"]:
        self._json(self.live.describe(unquote(pieces[3])))
      else:
        self._json({"error": "Not found."}, 404)
    except (KeyError, FileNotFoundError, PermissionError):
      self._json({"error": "Case or recorded evidence unavailable."}, 404)
    except LiveUnavailable as error:
      self._json({"error": str(error)}, 409)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
      return

  def do_POST(self):
    if not self._local_host() or self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
      self._json({"error": "Launch requests must come from the local Explorer."}, 403)
      return
    try:
      if self.path not in {"/api/live/open", "/api/live/stop"}:
        self._json({"error": "Not found."}, 404)
        return
      length = int(self.headers.get("Content-Length", "0"))
      if self.headers.get_content_type() != "application/json" or not 1 <= length <= 2048:
        raise ValueError("Expected a bounded JSON request.")
      self.connection.settimeout(5)
      body = json.loads(self.rfile.read(length))
      self.connection.settimeout(None)
      if self.path == "/api/live/stop" and body == {}:
        result = self.live.stop()
      elif (self.path == "/api/live/open" and isinstance(body, dict)
            and body.keys() == {"case_id", "mode"} and isinstance(body["case_id"], str)
            and body["mode"] in ("clean", "seeded")):
        result = self.live.open(body["case_id"], body["mode"])
      else:
        raise ValueError("Expected a case ID and a clean or seeded mode.")
      self._json(result)
    except KeyError:
      self._json({"error": "Unknown published case."}, 404)
    except LiveUnavailable as error:
      self._json({"error": str(error)}, 409)
    except (ValueError, TimeoutError):
      self._json({"error": "Invalid live request."}, 400)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
      return

  def _headers(self, mime, size, status=200, **extra):
    self.send_response(status)
    self.send_header("Content-Type", mime)
    self.send_header("Content-Length", str(size))
    self.send_header("X-Content-Type-Options", "nosniff")
    self.send_header("Content-Security-Policy",
                     "default-src 'none'; script-src 'self'; style-src 'self'; "
                     "img-src 'self'; media-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
    for name, value in extra.items():
      self.send_header(name, value)
    self.end_headers()

  def _send(self, data, mime, status=200):
    self._headers(mime, len(data), status)
    if self.command != "HEAD":
      self.wfile.write(data)

  def _json(self, data, status=200):
    self._send(json.dumps(data).encode(), "application/json; charset=utf-8", status)

  def _evidence(self, case_id, key):
    artifact = self.dataset.artifact(case_id, key)
    with self.dataset.resolve(artifact).open("rb") as stream:
      size = os.fstat(stream.fileno()).st_size
      if artifact.digest:
        # Verify the same opened file that will be served, even for a range request.
        if _sha256(stream) != artifact.digest:
          raise FileNotFoundError("Recorded media digest mismatch.")
        stream.seek(0)
      start, end, status = 0, size - 1, 200
      headers = {}
      if artifact.content_type == "video/mp4":
        headers["Accept-Ranges"] = "bytes"
        if range_header := self.headers.get("Range"):
          limits = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", range_header)
          if limits and limits[1]:
            start = int(limits[1])
            end = min(end, int(limits[2])) if limits[2] else end
          elif limits and limits[2]:
            start = max(0, size - int(limits[2]))
          else:
            start = size
          if not 0 <= start <= end:
            self._headers(artifact.content_type, 0, 416, **{"Content-Range": f"bytes */{size}"})
            return
          status = 206
          headers["Content-Range"] = f"bytes {start}-{end}/{size}"
      remaining = end - start + 1
      self._headers(artifact.content_type, remaining, status, **headers)
      if self.command == "HEAD":
        return
      stream.seek(start)
      while remaining:
        block = stream.read(min(remaining, 64 * 1024))
        if not block:
          break
        self.wfile.write(block)
        remaining -= len(block)


def create_server(host=HOST, port=0, *, dataset=None, live=None):
  if host != HOST:
    raise ValueError("Explorer only supports loopback binding.")
  loaded = Dataset() if dataset is None else dataset
  controller = LiveExplorer(loaded) if live is None else live

  class Handler(ExplorerHandler):
    dataset = loaded
    live = controller

  server = ThreadingHTTPServer((host, port), Handler)
  server.live = controller
  return server


def main(argv=None):
  parser = argparse.ArgumentParser(description="Inspect the saved AccessGraph benchmark evidence.")
  parser.add_argument("--port", type=int, default=8765, help="Preferred loopback port")
  parser.add_argument("--no-open", action="store_true", help="Do not open the default browser")
  args = parser.parse_args(argv)
  try:
    dataset = Dataset()
  except (OSError, ValueError, KeyError, TypeError) as error:
    parser.exit(1, f"Could not load canonical dataset: {error}\n")
  try:
    server = create_server(HOST, args.port, dataset=dataset)
  except OSError as error:
    if error.errno not in {getattr(socket, "WSAEADDRINUSE", 10048), 98, 48}:
      raise
    server = create_server(HOST, 0, dataset=dataset)
  with server:
    url = f"http://{HOST}:{server.server_port}/"
    print(f"Serving: {url}", flush=True)
    if not args.no_open:
      webbrowser.open(url)
    try:
      server.serve_forever()
    except KeyboardInterrupt:
      pass
    finally:
      server.live.shutdown()
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
