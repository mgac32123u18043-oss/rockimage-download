"""Quick test to simulate what the proxy does and print any errors."""
import urllib.request
import urllib.parse
import traceback

target_url = 'https://upload.wikimedia.org/wikipedia/commons/thumb/a/a7/Camponotus_flavomarginatus_ant.jpg/500px-Camponotus_flavomarginatus_ant.jpg'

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

try:
    req = urllib.request.Request(target_url, headers=headers, method='GET')
    response = urllib.request.urlopen(req, timeout=25)
    
    with response:
        remote_headers = response.info()
        content_type = remote_headers.get('Content-Type', 'image/jpeg')
        body_data = response.read()
        content_length = len(body_data)
        
        print(f"SUCCESS!")
        print(f"Content-Type: {content_type}")
        print(f"Body size: {content_length} bytes")
        print(f"Content-Length header: {remote_headers.get('Content-Length')}")
        
except Exception as e:
    print(f"ERROR: {e}")
    traceback.print_exc()
