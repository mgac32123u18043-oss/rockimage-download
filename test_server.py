"""Minimal test to reproduce the /download 500 error."""
import http.server
import socketserver
import urllib.request
import urllib.parse
import traceback
import sys

PORT = 5051

class TestHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        if parsed_url.path == '/download':
            query = urllib.parse.parse_qs(parsed_url.query)
            target_url = query.get('url', [None])[0]
            print(f"[DEBUG] target_url = {target_url}", flush=True)
            
            if target_url:
                try:
                    ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
                    headers = {
                        'User-Agent': ua,
                        'Accept': 'image/*,*/*;q=0.8',
                        'Referer': 'https://commons.wikimedia.org/',
                    }
                    req = urllib.request.Request(target_url, headers=headers, method='GET')
                    print(f"[DEBUG] Fetching from Wikimedia...", flush=True)
                    response = urllib.request.urlopen(req, timeout=25)
                    
                    with response:
                        content_type = response.info().get('Content-Type', 'image/jpeg')
                        body_data = response.read()
                        content_length = len(body_data)
                        print(f"[DEBUG] Got {content_length} bytes, type={content_type}", flush=True)
                        
                        self.send_response(200)
                        self.send_header('Content-Type', content_type)
                        self.send_header('Content-Length', str(content_length))
                        self.send_header('Access-Control-Allow-Origin', '*')
                        self.send_header('Access-Control-Expose-Headers', 'Content-Length')
                        self.end_headers()
                        self.wfile.write(body_data)
                        print(f"[DEBUG] Sent response OK", flush=True)
                except Exception as e:
                    print(f"[ERROR] {e}", flush=True)
                    traceback.print_exc()
                    self.send_response(500)
                    self.end_headers()
                    self.wfile.write(str(e).encode())
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"No url param")
        else:
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b"Test server OK")

print(f"Test server on http://localhost:{PORT}", flush=True)
with socketserver.TCPServer(("", PORT), TestHandler) as httpd:
    httpd.serve_forever()
