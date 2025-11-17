#!/usr/bin/env python3
import socket
import struct
import time
import os
import json
import threading
import shutil
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse


class DualRequestInstaller:
    def __init__(self):
        self.pc_ip = "192.168.100.243"
        self.ps4_ip = "192.168.100.12"
        self.callback_port = 9022
        self.file_port = 8080
        self.callback_connected = False
        self.callback_socket = None
        self.pkg_size = 0

    def install(self, pkg_path):
        print("🎮 DUAL REQUEST INSTALLER")
        print("=" * 50)

        if not os.path.exists(pkg_path):
            print(f"❌ File not found: {pkg_path}")
            return

        self.pkg_path = pkg_path
        self.pkg_name = os.path.basename(pkg_path)
        self.pkg_size = os.path.getsize(pkg_path)

        print(f"📦 Package: {self.pkg_name}")
        print(f"💾 Size: {self.pkg_size} bytes")

        # Start file server FIRST
        print(f"📡 Starting file server on port {self.file_port}...")
        if not self.start_file_server():
            return

        # Start callback server
        print(f"📡 Starting callback server on port {self.callback_port}...")
        self.start_callback_server()

        # Patch and send payload
        print("🔧 Patching payload...")
        payload = self.patch_payload()
        if not payload:
            return

        print("📤 Sending payload to GoldHEN...")
        if not self.send_payload(payload):
            return

        # Wait for callback
        print("⏳ Waiting for PS4 to connect back...")
        if not self.wait_for_callback():
            print("❌ PS4 did not connect back in time")
            return

        # Send metadata
        print("📨 Sending package info...")
        self.send_metadata()

        print("✅ Installation process completed!")
        print("🔄 Waiting for PS4 to download...")

        # Keep the program running
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n🛑 Shutting down...")

    def start_file_server(self):
        """Start file server that handles BOTH initial and range requests"""
        class FileHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                try:
                    parsed_path = urllib.parse.urlparse(self.path)
                    request_path = parsed_path.path
                    
                    print(f"📥 PS4 request: {self.path}")
                    
                    if request_path == f'/{self.server.installer.pkg_name}' or request_path == '/pkg':
                        self.handle_pkg_request()
                    elif request_path == '/package.json':
                        self.serve_json_file()
                    else:
                        print(f"⚠️ Unknown request: {request_path}")
                        self.send_error(404)
                        
                except BrokenPipeError:
                    print("📭 PS4 closed connection (normal)")
                except ConnectionResetError:
                    print("📭 Connection reset by PS4 (normal)")
                except Exception as e:
                    print(f"❌ File server error: {e}")
                    if not self.headers_sent:
                        self.send_error(500)

            def handle_pkg_request(self):
                """Handle BOTH initial requests and range requests"""
                installer = self.server.installer
                file_size = installer.pkg_size
                range_header = self.headers.get('Range')
                
                if range_header:
                    # Handle range request
                    self.serve_range_request(range_header, file_size)
                else:
                    # Handle initial request - serve entire file
                    print("📦 Initial request - serving entire file")
                    self.serve_entire_file(file_size)

            def serve_range_request(self, range_header, file_size):
                """Serve specific byte range"""
                print(f"📦 Range request: {range_header}")
                
                try:
                    # Parse range header
                    if not range_header.startswith('bytes='):
                        print(f"❌ Invalid range format: {range_header}")
                        self.send_error(416)
                        return
                    
                    range_str = range_header[6:]  # Remove "bytes="
                    range_parts = range_str.split('-')
                    
                    if len(range_parts) != 2:
                        print(f"❌ Invalid range parts: {range_parts}")
                        self.send_error(416)
                        return
                    
                    start_byte = int(range_parts[0]) if range_parts[0] else 0
                    end_byte = int(range_parts[1]) if range_parts[1] else (file_size - 1)
                    
                    # Validate range
                    if start_byte < 0 or start_byte >= file_size:
                        print(f"❌ Invalid start byte: {start_byte}")
                        self.send_error(416)
                        return
                    
                    if end_byte >= file_size:
                        end_byte = file_size - 1
                    
                    if start_byte > end_byte:
                        print(f"❌ Invalid range: {start_byte}-{end_byte}")
                        self.send_error(416)
                        return
                    
                    content_length = end_byte - start_byte + 1
                    
                    print(f"📦 Serving range: {start_byte}-{end_byte} ({content_length} bytes)")
                    
                    # Send range response
                    self.send_response(206)  # Partial Content
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Length', str(content_length))
                    self.send_header('Content-Range', f'bytes {start_byte}-{end_byte}/{file_size}')
                    self.send_header('Accept-Ranges', 'bytes')
                    self.send_header('Cache-Control', 'no-cache')
                    self.end_headers()
                    
                    # Stream the range
                    self.stream_range(self.server.installer.pkg_path, start_byte, content_length)
                    
                except Exception as e:
                    print(f"❌ Error serving range: {e}")
                    if not self.headers_sent:
                        self.send_error(500)

            def serve_entire_file(self, file_size):
                """Serve entire file for initial request"""
                print(f"📦 Serving entire file: {file_size} bytes")
                
                try:
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Length', str(file_size))
                    self.send_header('Accept-Ranges', 'bytes')
                    self.send_header('Cache-Control', 'no-cache')
                    self.end_headers()
                    
                    # Stream entire file
                    self.stream_range(self.server.installer.pkg_path, 0, file_size)
                    
                except Exception as e:
                    print(f"❌ Error serving entire file: {e}")
                    if not self.headers_sent:
                        self.send_error(500)

            def stream_range(self, file_path, start_byte, content_length):
                """Stream a specific byte range"""
                chunk_size = 64 * 1024  # 64KB chunks
                sent_bytes = 0
                
                try:
                    with open(file_path, 'rb') as f:
                        f.seek(start_byte)
                        
                        while sent_bytes < content_length:
                            remaining = content_length - sent_bytes
                            current_chunk_size = min(chunk_size, remaining)
                            
                            chunk = f.read(current_chunk_size)
                            if not chunk:
                                break
                            
                            try:
                                self.wfile.write(chunk)
                                sent_bytes += len(chunk)
                                
                                # Progress reporting
                                if sent_bytes % (5 * 1024 * 1024) < chunk_size:  # Every 5MB
                                    progress_pct = (sent_bytes / content_length) * 100
                                    print(f"📊 Progress: {progress_pct:.1f}% ({sent_bytes}/{content_length})")
                                
                            except (BrokenPipeError, ConnectionResetError):
                                print("📭 PS4 closed connection during transfer")
                                return
                    
                    print(f"✅ Transfer completed: {sent_bytes}/{content_length} bytes")
                    
                except Exception as e:
                    print(f"❌ Error streaming: {e}")

            def serve_json_file(self):
                """Serve package.json"""
                installer = self.server.installer
                data = {
                    "pieces": [
                        {
                            "fileOffset": 0,
                            "fileSize": installer.pkg_size,
                            "url": f"http://{installer.pc_ip}:{installer.file_port}/{installer.pkg_name}",
                            "hashValue": "0000000000000000000000000000000000000000"
                        }
                    ],
                    "originalFileSize": installer.pkg_size,
                    "packageDigest": "0000000000000000000000000000000000000000",
                    "numberOfSplitFiles": 1
                }
                
                json_data = json.dumps(data).encode('utf-8')
                
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(json_data)))
                self.end_headers()
                self.wfile.write(json_data)
                print("📄 Served package.json")

            def log_message(self, format, *args):
                pass  # Suppress default logging

        class FileServer(HTTPServer):
            def __init__(self, *args, **kwargs):
                self.installer = kwargs.pop('installer')
                super().__init__(*args, **kwargs)

        try:
            self.file_server = FileServer(
                (self.pc_ip, self.file_port), 
                FileHandler,
                installer=self
            )
            
            print(f"📦 File server ready: http://{self.pc_ip}:{self.file_port}/")
            file_thread = threading.Thread(target=self.file_server.serve_forever)
            file_thread.daemon = True
            file_thread.start()
            
            return True
            
        except Exception as e:
            print(f"❌ File server failed: {e}")
            return False

    def start_callback_server(self):
        """Start callback server"""
        def server_thread():
            try:
                server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                server_socket.settimeout(30)
                server_socket.bind(('0.0.0.0', self.callback_port))
                server_socket.listen(1)
                print(f"👂 Callback server on port {self.callback_port}...")
                client_socket, address = server_socket.accept()
                self.callback_connected = True
                self.callback_socket = client_socket
                print(f"✅ PS4 connected from {address}")
                
            except socket.timeout:
                print("❌ Timeout waiting for PS4")
            except Exception as e:
                print(f"❌ Callback error: {e}")
            finally:
                server_socket.close()

        thread = threading.Thread(target=server_thread, daemon=True)
        thread.start()

    def wait_for_callback(self, timeout=30):
        """Wait for PS4 to connect back"""
        for i in range(timeout):
            if self.callback_connected:
                return True
            time.sleep(1)
            if i % 5 == 0:
                print(f"   {i} seconds...")
        return False

    def send_metadata(self):
        """Send metadata"""
        if not self.callback_socket:
            print("❌ Callback socket not established")
            return

        try:
            content_id = "ED1633-PKGI13337_00-0000000000000000"
            bgft_type = "AC"
            pkg_url = f"http://{self.pc_ip}:{self.file_port}/{self.pkg_name}"

            print(f"📦 Sending metadata to PS4...")
            
            # Build packet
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

            time.sleep(2)
            
            print("🎯 PS4 should now download the package...")

        except Exception as e:
            print(f"❌ Error sending metadata: {e}")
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
            print(f"❌ Payload file not found: {payload_path}")
            return None

        try:
            with open(payload_path, 'rb') as f:
                payload_data = bytearray(f.read())

            placeholder = bytes([0xB4, 0xB4, 0xB4, 0xB4, 0xB4, 0xB4])
            offset = payload_data.find(placeholder)
            if offset == -1:
                print("❌ Could not find placeholder in payload")
                return None

            ip_bytes = bytes(int(x) for x in self.pc_ip.split('.'))
            port_bytes = struct.pack('>H', self.callback_port)

            payload_data[offset:offset + 4] = ip_bytes
            payload_data[offset + 4:offset + 6] = port_bytes

            print(f"✅ Patched payload")
            return bytes(payload_data)

        except Exception as e:
            print(f"❌ Error patching payload: {e}")
            return None

    def send_payload(self, payload):
        """Send payload to PS4"""
        try:
            with socket.create_connection((self.ps4_ip, 9090), timeout=10) as sock:
                sock.sendall(payload)
            print("✅ Payload sent")
            return True
        except Exception as e:
            print(f"❌ Error sending payload: {e}")
            return False


if __name__ == "__main__":
    import sys

    pkg_file = sys.argv[1] if len(sys.argv) > 1 else "FPKGi_v1.00.0-release.pkg"
    installer = DualRequestInstaller()
    installer.install(pkg_file)