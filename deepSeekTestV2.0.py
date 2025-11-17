#!/usr/bin/env python3
import socket
import struct
import time
import os
import json
import urllib.request

class DualRequestInstaller:
    def __init__(self):
        self.pc_ip = "192.168.100.243"
        self.ps4_ip = "192.168.100.12"
        self.callback_port = 9022
        self.npx_port = 8080
        self.callback_connected = False
        self.callback_socket = None
        self.pkg_size = 0
        self.pkg_name = ""
        self.content_id = ""
        self.bgft_type = "AC"  # Default, will try to detect from PKG

    def extract_pkg_metadata(self, pkg_url):
        """Extract Content ID and other metadata from PKG file"""
        print(f"🔍 Extracting metadata from PKG: {self.pkg_name}")
        
        try:
            # Download first 1MB of PKG to read headers
            req = urllib.request.Request(pkg_url)
            req.add_header('Range', 'bytes=0-1048576')  # First 1MB
            
            with urllib.request.urlopen(req) as response:
                pkg_header = response.read()
                
                # Try to find Content ID in the header (typically at offset 0x30)
                if len(pkg_header) >= 0x50:
                    # Content ID is usually 36 characters at offset 0x30
                    content_id_bytes = pkg_header[0x30:0x30+36]
                    content_id = content_id_bytes.decode('ascii', errors='ignore').strip('\x00')
                    
                    if content_id and len(content_id) >= 9:
                        self.content_id = content_id
                        print(f"✅ Found Content ID: {self.content_id}")
                        
                        # Determine BGFT type based on Content ID pattern
                        if content_id.startswith('UP'):
                            self.bgft_type = "AC"  # App/game
                        elif content_id.startswith('EP'):
                            self.bgft_type = "AL"  # Additional content
                        elif content_id.startswith('HP'):
                            self.bgft_type = "HG"  # Theme
                        else:
                            self.bgft_type = "AC"  # Default
                            
                        print(f"✅ Detected BGFT type: {self.bgft_type}")
                        return True
                
                # If standard method fails, try searching for Content ID pattern
                print("⚠️ Standard header parsing failed, searching for Content ID pattern...")
                return self.search_content_id_in_header(pkg_header)
                
        except Exception as e:
            print(f"❌ Error extracting PKG metadata: {e}")
            return False
        
        return False

    def search_content_id_in_header(self, pkg_header):
        """Search for Content ID pattern in PKG header"""
        try:
            # Look for common Content ID patterns
            patterns = [
                b'UP', b'EP', b'HP', b'IP', b'BP'  # Common PS4 Content ID prefixes
            ]
            
            for pattern in patterns:
                pos = pkg_header.find(pattern)
                if pos != -1 and pos + 36 <= len(pkg_header):
                    # Extract 36 bytes starting from pattern position
                    content_id_bytes = pkg_header[pos:pos+36]
                    content_id = content_id_bytes.decode('ascii', errors='ignore').strip('\x00')
                    
                    # Validate Content ID format
                    if (len(content_id) >= 9 and 
                        content_id[2] == '-' and 
                        content_id[9] == '_'):
                        self.content_id = content_id
                        
                        # Set BGFT type based on prefix
                        if content_id.startswith('UP'):
                            self.bgft_type = "AC"
                        elif content_id.startswith('EP'):
                            self.bgft_type = "AL" 
                        elif content_id.startswith('HP'):
                            self.bgft_type = "HG"
                        else:
                            self.bgft_type = "AC"
                            
                        print(f"✅ Found Content ID (searched): {self.content_id}")
                        print(f"✅ Detected BGFT type: {self.bgft_type}")
                        return True
                        
        except Exception as e:
            print(f"❌ Error searching for Content ID: {e}")
            
        # Fallback: generate a valid Content ID format
        print("⚠️ Could not extract Content ID, using fallback")
        self.content_id = f"UP9000-PKGI00000_00-{self.pkg_name.replace('.', '')[:16]:0<16}"
        self.bgft_type = "AC"
        print(f"⚠️ Using fallback Content ID: {self.content_id}")
        return True

    def install(self, pkg_name):
        print("🎮 DUAL REQUEST INSTALLER")
        print("=" * 50)

        self.pkg_name = pkg_name
        pkg_url = f"http://{self.pc_ip}:{self.npx_port}/{pkg_name}"

        # Get file size from npx server
        print(f"📡 Checking file on npx server: {pkg_url}")
        try:
            req = urllib.request.Request(pkg_url, method='HEAD')
            with urllib.request.urlopen(req) as response:
                self.pkg_size = int(response.headers.get('Content-Length', 0))
                print(f"✅ Found package: {pkg_name}")
                print(f"💾 Size: {self.pkg_size} bytes ({self.pkg_size / (1024*1024):.2f} MB)")
        except Exception as e:
            print(f"❌ Cannot access npx server: {e}")
            print(f"   Make sure npx http-server is running on port {self.npx_port}")
            return

        # Extract PKG metadata
        if not self.extract_pkg_metadata(pkg_url):
            print("❌ Failed to extract PKG metadata")
            return

        # Start callback server
        print(f"📡 Starting callback server on port {self.callback_port}...")
        import threading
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
        print("⏳ Waiting for PS4 to connect back...")
        if not self.wait_for_callback():
            print("❌ PS4 did not connect back in time")
            return

        # Send metadata
        print("📨 Sending package metadata to PS4...")
        self.send_metadata()

        # Stream file from npx server to PS4
        print("📦 Streaming package from npx server to PS4...")
        self.stream_file_from_npx(pkg_url)

        print("✅ Installation completed!")

    def start_callback_server(self):
        """Start callback server to receive PS4 connection"""
        try:
            server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.settimeout(30)
            server_socket.bind(('0.0.0.0', self.callback_port))
            server_socket.listen(1)
            
            client_socket, address = server_socket.accept()
            self.callback_connected = True
            self.callback_socket = client_socket
            print(f"✅ PS4 connected from {address[0]}")
            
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
        """Wait for PS4 callback"""
        for i in range(timeout):
            if self.callback_connected:
                return True
            time.sleep(1)
        return False

    def send_metadata(self):
        """Send package metadata to PS4"""
        if not self.callback_socket:
            print("❌ No callback socket")
            return

        try:
            # This URL is ignored by PS4 when we stream directly
            pkg_url = f"http://{self.pc_ip}:{self.npx_port}/{self.pkg_name}"

            url_data = pkg_url.encode('utf-8')
            name_data = self.pkg_name.encode('utf-8')
            id_data = self.content_id.encode('utf-8')
            type_data = self.bgft_type.encode('utf-8')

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

        except Exception as e:
            print(f"❌ Metadata error: {e}")

    def stream_file_from_npx(self, pkg_url):
        """Stream PKG file from npx server to PS4 through callback socket"""
        if not self.callback_socket:
            print("❌ No callback socket for streaming")
            return

        try:
            print(f"📥 Downloading from: {pkg_url}")
            
            # Open connection to npx server
            req = urllib.request.Request(pkg_url)
            with urllib.request.urlopen(req) as response:
                chunk_size = 256 * 1024  # 256KB chunks
                sent_bytes = 0
                last_report = 0

                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break

                    try:
                        self.callback_socket.sendall(chunk)
                        sent_bytes += len(chunk)

                        # Progress every 5MB
                        if sent_bytes - last_report >= 5 * 1024 * 1024:
                            progress = (sent_bytes / self.pkg_size) * 100
                            print(f"📊 {progress:.1f}% ({sent_bytes}/{self.pkg_size} bytes)")
                            last_report = sent_bytes

                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError) as e:
                        print(f"📭 PS4 disconnected at {sent_bytes}/{self.pkg_size} bytes")
                        return

                if sent_bytes == self.pkg_size:
                    print(f"✅ Transfer complete: {sent_bytes} bytes (100%)")
                else:
                    print(f"⚠️ Transfer incomplete: {sent_bytes}/{self.pkg_size} bytes")

        except Exception as e:
            print(f"❌ Stream error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            if self.callback_socket:
                try:
                    self.callback_socket.close()
                except:
                    pass

    def patch_payload(self):
        """Patch payload with PC IP and callback port"""
        payload_path = os.path.expanduser(
            "/Users/rajab/Downloadsa/DirectPackageInstaller-DN8/DirectPackageInstaller/DirectPackageInstaller/payload"
        )

        if not os.path.exists(payload_path):
            print(f"❌ Payload not found: {payload_path}")
            return None

        try:
            with open(payload_path, 'rb') as f:
                payload_data = bytearray(f.read())

            placeholder = bytes([0xB4, 0xB4, 0xB4, 0xB4, 0xB4, 0xB4])
            offset = payload_data.find(placeholder)
            if offset == -1:
                print("❌ Placeholder not found in payload")
                return None

            ip_bytes = bytes(int(x) for x in self.pc_ip.split('.'))
            port_bytes = struct.pack('>H', self.callback_port)

            payload_data[offset:offset + 4] = ip_bytes
            payload_data[offset + 4:offset + 6] = port_bytes

            print(f"✅ Payload patched: {self.pc_ip}:{self.callback_port}")
            return bytes(payload_data)

        except Exception as e:
            print(f"❌ Patch error: {e}")
            return None

    def send_payload(self, payload):
        """Send payload to PS4 GoldHEN"""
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