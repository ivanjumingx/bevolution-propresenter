"""Offline tests using synthetic responses and a temporary loopback server."""
import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
from urllib.error import HTTPError

import server


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.paths.append(self.path)
        self.send_response(self.server.status)
        if self.server.status == 302:
            self.send_header("Location", "/unexpected")
        self.end_headers()
        self.wfile.write(self.server.body)


class ConnectorTests(unittest.TestCase):
    def setUp(self):
        http = self.http = HTTPServer(("127.0.0.1", 0), Fixture)
        http.status, http.paths, http.body = 200, [], b'{"ok": true}'
        thread = threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        env = patch.dict(os.environ, PROPRESENTER_PORT=str(http.server_port))
        env.start()
        self.addCleanup(env.stop)

    def test_inventory(self):
        expected = {
            "/version", "/v1/libraries", "/v1/library/{library_id}",
            "/v1/presentation/{uuid}", "/v1/playlists", "/v1/playlist/{playlist_id}",
            "/v1/themes", "/v1/timers", "/v1/timers/current", "/v1/messages",
            "/v1/stage/layouts", "/v1/stage/layout_map", "/v1/presentation/active",
            "/v1/presentation/slide_index", "/v1/status/slide", "/v1/status/screens",
            "/v1/stage/screens",
        }
        self.assertEqual({r["path"] for r in server.ROUTES.values()}, expected)
        self.assertEqual(len(server.ROUTES), 17)
        for tool in server.tools():
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            path = server.ROUTES[tool["name"]]["path"]
            args = {}
            for key in tool["inputSchema"]["required"]:
                value = "00000000-0000-0000-0000-000000000000" if key == "uuid" else "A B"
                args[key] = value
                path = path.replace("{" + key + "}", value.replace(" ", "%20"))
            self.assertEqual(server.retrieve(tool["name"], args), {"ok": True})
            self.assertEqual(self.http.paths[-1], path)
        self.assertEqual(len(self.http.paths), 17)

    def test_reject(self):
        for value in ("", "..", "x/y", "x%2fy", "a?b", "a#b", "x\\y", "a\n", "a"*257, 5):
            with self.assertRaises(ValueError):
                server.retrieve("get_playlist", {"playlist_id": value})
        for name, args in [("trigger", {}), ("get_presentation", {"uuid": "active"}),
                           ("list_timers", {"url": "x"}), ("get_playlist", {})]:
            with self.assertRaises(ValueError):
                server.retrieve(name, args)
        self.assertFalse(self.http.paths)

    def test_port(self):
        for value in ("", "0", "65536", "9999/path", "host", "1@host"):
            os.environ["PROPRESENTER_PORT"] = value
            with self.assertRaises(ValueError):
                server.endpoint()

    def test_no_redirect(self):
        self.http.status = 302
        with self.assertRaises(HTTPError) as caught:
            server.retrieve("test_connection", {})
        caught.exception.close()
        self.assertEqual(self.http.paths, ["/version"])

    def test_limit(self):
        with patch.object(server, "LIMIT", 3), self.assertRaises(ValueError):
            server.retrieve("test_connection", {})

    def test_error_privacy(self):
        self.http.body = b"private example"
        result = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                "params": {"name": "test_connection"}})
        self.assertTrue(result["result"]["isError"])
        self.assertNotIn("private example", str(result))

    def test_stdio(self):
        messages = [("initialize", {}), ("tools/list", {}),
                    ("tools/call", {"name": "test_connection"}), ("ping", {})]
        lines = ["bad", '{"jsonrpc":"2.0","method":"notifications/initialized"}']
        lines += [json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params})
                  for i, (method, params) in enumerate(messages)]
        proc = subprocess.run([sys.executable, "-B", server.__file__],
                              input="\n".join(lines)+"\n", text=True, capture_output=True,
                              timeout=10, check=True)
        replies = list(map(json.loads, proc.stdout.splitlines()))
        self.assertEqual(len(replies), 5)
        self.assertEqual(replies[0]["error"]["code"], -32700)
        self.assertEqual(len(replies[2]["result"]["tools"]), 17)
        self.assertEqual(json.loads(replies[3]["result"]["content"][0]["text"]), {"ok": True})
        self.assertEqual(replies[4]["result"], {})
