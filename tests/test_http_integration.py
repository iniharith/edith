import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from edith.web.http_provider import HttpSearchProvider

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/search"):
            body = json.dumps({"results": [{"url": "http://local/source", "title": "Local", "text": "evidence", "authority": 1, "freshness": 1}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)
        else:
            body = b"<html><title>Page</title><body>hello <b>EDITH</b></body></html>"
            self.send_response(200); self.end_headers(); self.wfile.write(body)
    def log_message(self, *_args):
        pass

class HttpIntegrationTests(unittest.TestCase):
    def test_search_and_page_retrieval(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            provider = HttpSearchProvider(f"http://127.0.0.1:{server.server_port}/search")
            self.assertEqual(len(provider.search("test").sources), 1)
            page = provider.retrieve(f"http://127.0.0.1:{server.server_port}/page")
            self.assertIn("EDITH", page.text)
        finally:
            server.shutdown(); thread.join(); server.server_close()
