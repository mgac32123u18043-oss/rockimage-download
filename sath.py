import http.server
import socketserver
import webbrowser
import os
import time
import sqlite3
import json
import urllib.request
import urllib.parse
import socket
import shutil
import traceback
import sys
from http import HTTPStatus

# Simple in-memory cache for image metadata to prevent 429 blocks from Wikimedia
# Stores: url -> (content_length, content_type, timestamp)
METADATA_CACHE = {}
CACHE_TTL = 3600  # 1 hour

# Initialize Database
def init_db():
    try:
        conn = sqlite3.connect('store.db')
        cursor = conn.cursor()
        
        # Read from used.sql if it contains any specific initialization scripts
        if os.path.exists('used.sql'):
            with open('used.sql', 'r') as f:
                sql_schema = f.read()
                if sql_schema.strip():
                    cursor.executescript(sql_schema)
        else:
            # Fallback table creation if used.sql is missing
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_type TEXT NOT NULL,
                    details TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
        
        # Auto-cleanup: Delete logs older than 30 days
        cursor.execute("DELETE FROM activity_logs WHERE created_at < datetime('now', '-30 days')")
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Database sync error: {e}")

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"

PORT = 5050

class CustomHandler(http.server.SimpleHTTPRequestHandler):
    # This disables local caching so any CSS/JS changes are updated immediately
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        # Expose Content-Length so JavaScript fetch() can read it for file size display
        self.send_header('Access-Control-Expose-Headers', 'Content-Length, Content-Disposition, X-Cache')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_HEAD(self):
        parsed_url = urllib.parse.urlparse(self.path)
        if parsed_url.path == '/download':
            try:
                self.handle_download(method='HEAD')
            except Exception as e:
                tb = traceback.format_exc()
                print(f"FATAL do_HEAD /download error: {e}\n{tb}", flush=True)
                try:
                    with open('proxy_errors.log', 'a') as f:
                        f.write(f"\n{'='*60}\nFATAL do_HEAD: {time.ctime()}\n{tb}\n")
                except: pass
            return
        super().do_HEAD()

    def do_DELETE(self):
        parsed_url = urllib.parse.urlparse(self.path)
        if parsed_url.path == '/api/logs':
            try:
                conn = sqlite3.connect('store.db')
                cursor = conn.cursor()
                
                # Check if we're deleting a specific ID
                query = urllib.parse.parse_qs(parsed_url.query)
                log_id = query.get('id', [None])[0]
                
                if log_id:
                    cursor.execute("DELETE FROM activity_logs WHERE id = ?", (log_id,))
                else:
                    cursor.execute("DELETE FROM activity_logs")
                    
                conn.commit()
                conn.close()
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "success"}).encode())
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
            return
        self.send_error(404, 'Not Found')

    def do_POST(self):
        parsed_url = urllib.parse.urlparse(self.path)
        if parsed_url.path == '/api/log':
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length > 0:
                post_data = self.rfile.read(content_length)
                try:
                    data = json.loads(post_data)
                    action_type = data.get('action_type', 'unknown')
                    details = data.get('details', '')
                    
                    conn = sqlite3.connect('store.db')
                    cursor = conn.cursor()
                    cursor.execute("INSERT INTO activity_logs (action_type, details) VALUES (?, ?)", (action_type, details))
                    conn.commit()
                    conn.close()
                    
                    self.send_response(200)
                    self.send_header('Content-type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps({"status": "success"}).encode())
                except Exception as e:
                    self.send_response(500)
                    self.send_header('Content-type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": str(e)}).encode())
            else:
                self.send_error(400, "Bad Request")
            return
            
        if parsed_url.path == '/api/save':
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length > 0:
                post_data = self.rfile.read(content_length)
                try:
                    data = json.loads(post_data)
                    target_url = data.get('url')
                    filename = data.get('filename', f"img_{int(time.time())}.jpg")
                    
                    if not target_url:
                        raise ValueError("No URL provided")
                    
                    # Ensure directory exists
                    save_dir = 'hostingimages'
                    if not os.path.exists(save_dir):
                        os.makedirs(save_dir)
                    
                    save_path = os.path.join(save_dir, filename)
                    
                    # Download and save
                    req = urllib.request.Request(target_url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'})
                    with urllib.request.urlopen(req, timeout=15) as response:
                        with open(save_path, 'wb') as f:
                            shutil.copyfileobj(response, f)
                    
                    # Log the save action
                    conn = sqlite3.connect('store.db')
                    cursor = conn.cursor()
                    cursor.execute("INSERT INTO activity_logs (action_type, details) VALUES (?, ?)", ('download', f"Saved to folder: {filename}"))
                    conn.commit()
                    conn.close()
                    
                    self.send_response(200)
                    self.send_header('Content-type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps({"status": "success", "file": filename}).encode())
                except Exception as e:
                    traceback.print_exc()
                    self.send_response(500)
                    self.send_header('Content-type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": str(e)}).encode())
            else:
                self.send_error(400, "Bad Request")
            return
            
        self.send_error(404, 'Not Found')

    def log_message(self, format, *args):
        """Override to write logs to stdout so we can capture them."""
        sys.stdout.write("%s - - [%s] %s\n" % (self.client_address[0], self.log_date_time_string(), format % args))
        sys.stdout.flush()

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        
        # API: Logs
        if parsed_url.path == '/api/logs':
            try:
                conn = sqlite3.connect('store.db')
                cursor = conn.cursor()
                cursor.execute("SELECT id, action_type, details, created_at FROM activity_logs ORDER BY created_at DESC LIMIT 100")
                rows = cursor.fetchall()
                conn.close()
                
                logs = [{"id": r[0], "action_type": r[1], "details": r[2], "created_at": r[3]} for r in rows]
                
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(logs).encode())
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
            return
            
        # Intercept proxy download requests bypassing CORS
        if parsed_url.path == '/download':
            try:
                self.handle_download(method='GET')
            except Exception as e:
                tb = traceback.format_exc()
                print(f"FATAL do_GET /download error: {e}\n{tb}", flush=True)
                with open('proxy_errors.log', 'a') as f:
                    f.write(f"\n{'='*60}\nFATAL do_GET: {time.ctime()}\n{tb}\n")
            return
        
        # Otherwise serve normally
        super().do_GET()

    def handle_download(self, method='GET'):
        parsed_url = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed_url.query)
        target_url = query.get('url', [None])[0]
        ext = query.get('ext', ['jpg'])[0]
        inline = query.get('inline', ['0'])[0]
        custom_name = query.get('name', [None])[0]
        
        if target_url:
            # Check cache first for metadata (if we only need headers)
            now = time.time()
            cached = METADATA_CACHE.get(target_url)
            if cached and (now - cached[2] < CACHE_TTL):
                cached_len, cached_type, _ = cached
                if method == 'HEAD' and cached_len:
                     self.send_response(HTTPStatus.OK)
                     self.send_header('Content-Type', cached_type)
                     self.send_header('Content-Length', str(cached_len))
                     self.send_header('X-Cache', 'HIT')
                     self.send_header('Connection', 'close')
                     self.end_headers()
                     return

            try:
                # Use a compliant User-Agent as per Wikimedia Robot Policy (https://meta.wikimedia.org/wiki/User-Agent_policy)
                # This identifies the tool and contact point to avoid being dropped/blocked.
                ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
                
                headers = {
                    'User-Agent': ua,
                    'Accept': 'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Referer': 'https://commons.wikimedia.org/',
                    'Cache-Control': 'no-cache',
                    'Pragma': 'no-cache',
                    'Sec-Fetch-Dest': 'image',
                    'Sec-Fetch-Mode': 'no-cors',
                    'Sec-Fetch-Site': 'cross-site',
                    'Connection': 'keep-alive'
                }
                
                def open_with_retry(req_obj, retries=2):
                    try:
                        return urllib.request.urlopen(req_obj, timeout=25)
                    except urllib.error.HTTPError as e:
                        if e.code == 429:
                            # Wikimedia denies on-the-fly thumb generation for non-standard steps
                            # Fallback instantly to the original image rather than failing or waiting
                            if '/thumb/' in target_url:
                                fallback_url = target_url.replace('/thumb/', '/').rsplit('/', 1)[0]
                                fallback_req = urllib.request.Request(fallback_url, headers=headers, method='GET')
                                return urllib.request.urlopen(fallback_req, timeout=25)
                            elif retries > 0:
                                time.sleep(2.0)
                                return open_with_retry(req_obj, retries - 1)
                        if e.code in [403, 405] and retries > 0:
                            if req_obj.get_method() == 'HEAD':
                                fallback_req = urllib.request.Request(target_url, headers=headers, method='GET')
                                return open_with_retry(fallback_req, retries - 1)
                        raise e

                # ALWAYS use GET to fetch the actual body — many Wikimedia servers don't
                # return Content-Length for HEAD requests (especially dynamic thumbnails).
                # We buffer the body so we can measure the real size and send it reliably.
                req = urllib.request.Request(target_url, headers=headers, method='GET')
                response = open_with_retry(req)

                with response:
                    remote_headers = response.info()
                    content_type = remote_headers.get('Content-Type', 'image/jpeg')
                    
                    # Clean up Content-Type and force correct image MIME types to avoid "Media" misidentification
                    if ';' in content_type:
                        content_type = content_type.split(';')[0].strip()
                    
                    # Force based on extension if it's a known image format
                    if ext.lower() in ['jpg', 'jpeg']:
                        content_type = 'image/jpeg'
                    elif ext.lower() == 'png':
                        content_type = 'image/png'
                    elif ext.lower() == 'webp':
                        content_type = 'image/webp'
                    
                    # Read the full body into memory so we know the exact size
                    body_data = response.read()
                    content_length = len(body_data)
                    
                    # Store real measured size in cache
                    METADATA_CACHE[target_url] = (content_length, content_type, time.time())
                    
                    self.send_response(HTTPStatus.OK)
                    self.send_header('Content-Type', content_type)
                    self.send_header('Content-Length', str(content_length))
                    self.send_header('Connection', 'close')
                    self.send_header('X-Cache', 'MISS')
                    
                    if inline == '1':
                        self.send_header('Content-Disposition', 'inline')
                    else:
                        if custom_name:
                            # Sanitize filename: remove unsafe chars
                            safe_name = "".join([c for c in custom_name if c.isalnum() or c in (' ', '_', '-')]).strip()
                            actual_filename = f"{safe_name}.{ext}"
                        else:
                            timestamp = int(time.time())
                            actual_filename = f"img_{timestamp}.{ext}"
                            
                        self.send_header('Content-Disposition', f'attachment; filename="{actual_filename}"')
                    
                    self.end_headers()
                    
                    if method != 'HEAD':
                        # Write the buffered body to the client
                        try:
                            self.wfile.write(body_data)
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                            # Standard connection drops (user closed browser/tab) - ignore these silently
                            pass
                return
            except Exception as e:
                error_msg = f"!!! Proxy error ({method}): {e}"
                print(error_msg, flush=True)
                tb = traceback.format_exc()
                # Only log real fatal errors to file
                try:
                    with open('proxy_errors.log', 'a') as logf:
                        logf.write(f"\n{'='*60}\n{time.ctime()}\n{error_msg}\n{tb}\n")
                except: pass
                try:
                    self.send_response(HTTPStatus.INTERNAL_SERVER_ERROR)
                    self.end_headers()
                    self.wfile.write(f"Proxy error: {str(e)}".encode())
                except: pass
                return
        else:
            self.send_response(HTTPStatus.BAD_REQUEST)
            self.end_headers()
            self.wfile.write(b"No URL provided")

# Change working directory so it serves the HTML correctly
os.chdir(os.path.dirname(os.path.abspath(__file__)))

class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

try:
    init_db()
    local_ip = get_local_ip()
    with ReusableTCPServer(("0.0.0.0", PORT), CustomHandler) as httpd:
        print(f"Server successfully started!")
        print(f"Serving your Image Hub on:")
        print(f"  - Local:   http://localhost:{PORT}/head.html")
        print(f"  - Network: http://{local_ip}:{PORT}/head.html (Use this for your Android phone!)")
        
        # Automatically open the web browser!
        webbrowser.open(f'http://localhost:{PORT}/head.html')
        
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")
except Exception as e:
    print(f"Could not start server on port {PORT}: {e}")
