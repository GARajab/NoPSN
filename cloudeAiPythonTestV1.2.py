#!/usr/bin/env python3
import socket
import struct
import time
import os
import json
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse
import urllib.request

class DualRequestInstaller:
    def __init__(self):
        self.pc_ip = "192.168.100.243"
        self.ps4_ip = "192.168.100.12"
        self.callback_port = 9022
        self.proxy_port = 8081  # Python proxy port (PS4 connects here)
        self.npx_port = 8080     # NPX server port (Python fetches from here)
        self.callback_connected = False
        self.callback_socket = None
        self.pkg_size = 0
        self.pkg_name = ""

    def install(self, pkg_name):
        print("🎮 DUAL REQUEST INSTALLER (NPX PROXY MODE)")
        print("=" * 50)

        self.pkg_name = pkg_name
        npx_url = f"http://{self.pc_ip}:{self.npx_port}/{pkg_name}"

        # Get file size from npx server
        print(f"📡 Checking npx server: {npx_url}")
        try:
            req = urllib.request.Request(npx_url, method='HEAD')
            with urllib.request.urlopen(req) as response:
                self.pkg_size = int(response.headers.get('Content-Length', 0))
                print(f"✅ Found: {pkg_name}")
                print(f"💾 Size: {self.pkg_size} bytes ({self.pkg_size / (1024*1024):.2f} MB)")
        except Exception as e:
            print(f"❌ Cannot access npx server: {e}")
            print(f"   Make sure: npx http-server -p {self.npx_port}")
            return

        # Start proxy HTTP server
        print(f"📡 Starting proxy on port {self.proxy_port}...")
        if not self.start_proxy_server():
            return

        # Start callback server
        print(f"📡 Starting callback on port {self.callback_port}...")
        callback_thread = threading.Thread(target=self.start_callback_server, daemon=True)
        callback_thread.start()

        # Patch and send payload
        print("🔧 Patching payload...")
        payload = self.patch_payload()
        if not payload:
            return

        print("📤 Sending payload to GoldHEN...")
        if not self.send_payload(payload):
            return

        # Wait for callback
        print("⏳ Waiting for PS4 callback...")
        if not self.wait_for_callback():
            print("❌ PS4 did not connect back")
            return

        # Send metadata (PS4 will download from proxy)
        print("📨 Sending metadata...")
        self.send_metadata()

        print("✅ Done! PS4 downloading from proxy...")
        print(f"🔗 PS4 → Proxy:{self.proxy_port} → NPX:{self.npx_port}")

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n🛑 Shutdown")

    def start_proxy_server(self):
        """HTTP proxy that fetches from NPX server"""
        class ProxyHandler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            
            def do_HEAD(self):
                try:
                    parsed = urllib.parse.urlparse(self.path)
                    path = parsed.path
                    
                    if path == f'/{self.server.installer.pkg_name}':
                        installer = self.server.installer
                        
                        self.send_response(200)
                        self.send_header('Content-Type', 'application/octet-stream')
                        self.send_header('Content-Length', str(installer.pkg_size))
                        self.send_header('Accept-Ranges', 'bytes')
                        self.send_header('Connection', 'keep-alive')
                        self.end_headers()
                        print(f"📋 HEAD OK")
                    else:
                        self.send_error(404)
                        
                except Exception as e:
                    print(f"❌ HEAD error: {e}")

            def do_GET(self):
                try:
                    parsed = urllib.parse.urlparse(self.path)
                    path = parsed.path
                    
                    user_agent = self.headers.get('User-Agent', '')
                    range_header = self.headers.get('Range')
                    
                    print(f"📥 GET {path}")
                    if 'PlayStation' in user_agent:
                        print(f"   🎮 PS4 request")
                    if range_header:
                        print(f"   📦 Range: {range_header}")
                    
                    if path == f'/{self.server.installer.pkg_name}':
                        self.proxy_request()
                    else:
                        self.send_error(404)
                        
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError) as e:
                    print(f"📭 Connection closed: {e.__class__.__name__}")
                except Exception as e:
                    print(f"❌ GET error: {e}")

            def proxy_request(self):
                """Proxy request to NPX server"""
                installer = self.server.installer
                npx_url = f"http://{installer.pc_ip}:{installer.npx_port}/{installer.pkg_name}"
                range_header = self.headers.get('Range')
                
                try:
                    # Build request to NPX
                    req = urllib.request.Request(npx_url)
                    if range_header:
                        req.add_header('Range', range_header)
                    
                    # Fetch from NPX
                    with urllib.request.urlopen(req) as npx_response:
                        status = npx_response.status
                        
                        if status == 206:
                            # Range response
                            content_range = npx_response.headers.get('Content-Range', '')
                            content_length = npx_response.headers.get('Content-Length', '0')
                            
                            self.send_response(206)
                            self.send_header('Content-Type', 'application/octet-stream')
                            self.send_header('Content-Length', content_length)
                            self.send_header('Content-Range', content_range)
                            self.send_header('Accept-Ranges', 'bytes')
                            self.send_header('Connection', 'keep-alive')
                            self.end_headers()
                            
                            print(f"   ✅ 206 Proxying range")
                            self.stream_from_npx(npx_response, int(content_length))
                            
                        elif status == 200:
                            # Full file
                            content_length = npx_response.headers.get('Content-Length', str(installer.pkg_size))
                            
                            self.send_response(200)
                            self.send_header('Content-Type', 'application/octet-stream')
                            self.send_header('Content-Length', content_length)
                            self.send_header('Accept-Ranges', 'bytes')
                            self.send_header('Connection', 'keep-alive')
                            self.end_headers()
                            
                            print(f"   ✅ 200 Proxying full file")
                            # Don't stream body if PS4 will close immediately
                            
                        else:
                            print(f"   ❌ NPX returned {status}")
                            self.send_error(500)
                            
                except Exception as e:
                    print(f"❌ Proxy error: {e}")

            def stream_from_npx(self, response, expected_length):
                """Stream from NPX to PS4"""
                chunk_size = 256 * 1024
                sent = 0
                last_report = 0
                
                try:
                    while sent < expected_length:
                        remaining = expected_length - sent
                        chunk = response.read(min(chunk_size, remaining))
                        if not chunk:
                            break
                        
                        try:
                            self.wfile.write(chunk)
                            sent += len(chunk)
                            
                            if sent - last_report >= 5 * 1024 * 1024:
                                pct = (sent / expected_length) * 100
                                print(f"   📊 {pct:.1f}% ({sent}/{expected_length})")
                                last_report = sent
                                
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                            print(f"   📭 PS4 closed at {sent}/{expected_length}")
                            return
                    
                    if sent == expected_length:
                        print(f"   ✅ Complete: {sent} bytes")
                    else:
                        print(f"   ⚠️ Incomplete: {sent}/{expected_length}")
                        
                except Exception as e:
                    print(f"   ❌ Stream error: {e}")

            def log_message(self, format, *args):
                pass

        class ProxyServer(HTTPServer):
            def __init__(self, *args, **kwargs):
                self.installer = kwargs.pop('installer')
                super().__init__(*args, **kwargs)

        try:
            self.proxy_server = ProxyServer(
                (self.pc_ip, self.proxy_port),
                ProxyHandler,
                installer=self
            )
            
            print(f"✅ Proxy ready on port {self.proxy_port}")
            print(f"   NPX source: port {self.npx_port}")
            
            proxy_thread = threading.Thread(target=self.proxy_server.serve_forever)
            proxy_thread.daemon = True
            proxy_thread.start()
            
            return True
            
        except OSError as e:
            print(f"❌ Proxy failed: {e}")
            return False

    def start_callback_server(self):
        """Callback server for PS4"""
        try:
            server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.settimeout(30)
            server_socket.bind(('0.0.0.0', self.callback_port))
            server_socket.listen(1)
            
            client_socket, address = server_socket.accept()
            self.callback_connected = True
            self.callback_socket = client_socket
            print(f"✅ PS4 callback: {address[0]}")
            
        except socket.timeout:
            print("❌ Callback timeout")
        except Exception as e:
            print(f"❌ Callback error: {e}")
        finally:
            try:
                server_socket.close()
            except:
                pass

    def wait_for_callback(self, timeout=30):
        for i in range(timeout):
            if self.callback_connected:
                return True
            time.sleep(1)
        return False

    def send_metadata(self):
        """Send metadata pointing to proxy server"""
        if not self.callback_socket:
            print("❌ No callback socket")
            return

        try:
            content_id = "ED1633-PKGI13337_00-0000000000000000"
            bgft_type = "AC"
            # Point PS4 to the proxy server
            pkg_url = f"http://{self.pc_ip}:{self.proxy_port}/{self.pkg_name}"

            url_data = pkg_url.encode('utf-8')
            name_data = self.pkg_name.encode('utf-8')
            id_data = content_id.encode('utf-8')
            type_data = bgft_type.encode('utf-8')

            packet = bytearray()
            packet.extend(struct.pack('<I', 1))
            packet.extend(struct.pack('<I', len(url_data)))
            packet.extend(url_data)
            packet.extend(struct.pack('<I', len(name_data)))
            packet.extend(name_data)
            packet.extend(struct.pack('<I', len(id_data)))
            packet.extend(id_data)
            packet.extend(struct.pack('<I', len(type_data)))
            packet.extend(type_data)
            packet.extend(struct.pack('<Q', self.pkg_size))
            packet.extend(struct.pack('<I', 0))

            self.callback_socket.sendall(packet)
            print("✅ Metadata sent")
            time.sleep(1)

        except Exception as e:
            print(f"❌ Metadata error: {e}")
        finally:
            if self.callback_socket:
                try:
                    self.callback_socket.close()
                except:
                    pass

    def patch_payload(self):
        """Patch payload"""
        payload_path = os.path.expanduser(
            "/Users/rajab/Downloadsa/DirectPackageInstaller-DN8/DirectPackageInstaller/DirectPackageInstaller/payload"
        )

        if not os.path.exists(payload_path):
            print(f"❌ Payload not found")
            return None

        try:
            with open(payload_path, 'rb') as f:
                payload_data = bytearray(f.read())

            placeholder = bytes([0xB4, 0xB4, 0xB4, 0xB4, 0xB4, 0xB4])
            offset = payload_data.find(placeholder)
            if offset == -1:
                print("❌ Placeholder not found")
                return None

            ip_bytes = bytes(int(x) for x in self.pc_ip.split('.'))
            port_bytes = struct.pack('>H', self.callback_port)

            payload_data[offset:offset + 4] = ip_bytes
            payload_data[offset + 4:offset + 6] = port_bytes

            print(f"✅ Patched: {self.pc_ip}:{self.callback_port}")
            return bytes(payload_data)

        except Exception as e:
            print(f"❌ Patch error: {e}")
            return None

    def send_payload(self, payload):
        """Send payload to GoldHEN"""
        try:
            with socket.create_connection((self.ps4_ip, 9090), timeout=10) as sock:
                sock.sendall(payload)
            print("✅ Payload sent")
            return True
        except Exception as e:
            print(f"❌ Send error: {e}")
            return False


if __name__ == "__main__":
    import sys
    pkg_name = sys.argv[1] if len(sys.argv) > 1 else "FPKGi_v1.00.0-release.pkg"
    installer = DualRequestInstaller()
    installer.install(pkg_name)