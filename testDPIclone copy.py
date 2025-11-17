#!/usr/bin/env python3
import socket
import struct
import time
import os
import json
import threading
import shutil

class BGFTFixedInstaller:
    def __init__(self):
        self.pc_ip = "192.168.100.243"
        self.ps4_ip = "192.168.100.12"
        self.callback_port = 9022
        self.callback_connected = False
        self.callback_socket = None

    def install(self, pkg_path):
        print("🎮 BGFT-FIXED INSTALLER")
        print("=" * 50)

        if not os.path.exists(pkg_path):
            print(f"❌ File not found: {pkg_path}")
            return

        pkg_name = os.path.basename(pkg_path)
        pkg_size = os.path.getsize(pkg_path)

        print(f"📦 Package: {pkg_name}")
        print(f"💾 Size: {pkg_size} bytes")

        # Create JSON file with CORRECT structure
        json_url = f"http://{self.pc_ip}:8080/package.json"
        self.create_json_file(pkg_name, pkg_size)
        print(f"📄 JSON: {json_url}")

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

        # Send CORRECT BGFT metadata
        print("📨 Sending BGFT-compatible package info...")
        self.send_bgft_metadata(pkg_name, pkg_size)

        print("✅ Installation process completed!")

    def create_json_file(self, pkg_name, pkg_size):
        """Create package.json with correct DPI structure"""
        data = {
            "pieces": [
                {
                    "fileOffset": 0,
                    "fileSize": pkg_size,
                    "url": f"http://{self.pc_ip}:8080/{pkg_name}",
                    "hashValue": "0000000000000000000000000000000000000000"
                }
            ],
            "originalFileSize": pkg_size,
            "packageDigest": "0000000000000000000000000000000000000000",
            "numberOfSplitFiles": 1
        }
        with open("package.json", "w") as f:
            json.dump(data, f, indent=2)

    def start_callback_server(self):
        """Start the callback server"""
        def server_thread():
            try:
                server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                server_socket.settimeout(30)
                server_socket.bind(('0.0.0.0', self.callback_port))
                server_socket.listen(1)
                print(f"👂 Listening on port {self.callback_port}...")
                client_socket, address = server_socket.accept()
                self.callback_connected = True
                self.callback_socket = client_socket
                print(f"✅ PS4 connected from {address}")
                
                # PS4 might send some initial data
                try:
                    client_socket.settimeout(2)
                    initial_data = client_socket.recv(1024)
                    if initial_data:
                        print(f"📨 PS4 sent initial data: {initial_data.hex()}")
                except socket.timeout:
                    print("📭 No initial data from PS4")
                    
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

    def send_bgft_metadata(self, pkg_name, pkg_size):
        """
        Send metadata with CORRECT BGFT parameters
        Based on exact DPI implementation
        """
        if not self.callback_socket:
            print("❌ Callback socket not established")
            return

        try:
            # CORRECT VALUES for your FPKGi package
            content_id = "EP4133-CUSA17777_00-FPKGI00000000000"  # Common FPKGi pattern
            bgft_type = "AC"  # Application Content (NOT AC_game_delta)
            
            # The URL should point directly to the PKG file, NOT the JSON
            pkg_url = f"http://{self.pc_ip}:8080/{pkg_name}"
            
            print(f"📦 Content ID: {content_id}")
            print(f"📦 BGFT Type: {bgft_type}")
            print(f"📦 PKG URL: {pkg_url}")
            print(f"📦 Name: {pkg_name}")
            print(f"📦 Size: {pkg_size}")

            # Convert to bytes
            url_data = pkg_url.encode('utf-8')  # DIRECT PKG URL, not JSON
            name_data = pkg_name.encode('utf-8')
            id_data = content_id.encode('utf-8')
            type_data = bgft_type.encode('utf-8')  # Just "AC"
            icon_data = b''  # No icon

            # Build packet EXACTLY like DPI does
            packet = bytearray()

            # Command: 1 = new package (uint32)
            packet.extend(struct.pack('<I', 1))
            
            # URL length + data (DIRECT PKG URL)
            packet.extend(struct.pack('<I', len(url_data)))
            packet.extend(url_data)
            
            # Name length + data  
            packet.extend(struct.pack('<I', len(name_data)))
            packet.extend(name_data)
            
            # Content ID length + data
            packet.extend(struct.pack('<I', len(id_data)))
            packet.extend(id_data)
            
            # BGFT Type length + data (just "AC")
            packet.extend(struct.pack('<I', len(type_data)))
            packet.extend(type_data)

            # Package size (uint64)
            packet.extend(struct.pack('<Q', pkg_size))

            # Icon data (length + data)
            packet.extend(struct.pack('<I', 0))  # Always 0 for no icon

            print(f"📦 Sending {len(packet)} byte BGFT packet...")
            print(f"📦 Packet structure:")
            print(f"   Command: 1")
            print(f"   URL: {pkg_url} ({len(url_data)} bytes)")
            print(f"   Name: {pkg_name} ({len(name_data)} bytes)") 
            print(f"   Content ID: {content_id} ({len(id_data)} bytes)")
            print(f"   BGFT Type: {bgft_type} ({len(type_data)} bytes)")
            print(f"   Size: {pkg_size}")
            print(f"   Icon: 0 bytes")

            # Send the data
            total_sent = 0
            chunk_size = 1024
            
            while total_sent < len(packet):
                chunk = packet[total_sent:total_sent + chunk_size]
                sent = self.callback_socket.send(chunk)
                if sent == 0:
                    raise RuntimeError("Socket connection broken")
                total_sent += sent

            print(f"✅ Sent {total_sent} bytes to PS4")

            # Wait for response
            try:
                self.callback_socket.settimeout(10)
                response = self.callback_socket.recv(1024)
                if response:
                    print(f"📨 PS4 response: {response.hex()}")
                    if response == b'\x01':
                        print("✅ PS4 accepted the package!")
                    else:
                        print(f"⚠️ PS4 response code: {response.hex()}")
                else:
                    print("📭 PS4 closed connection (may be normal)")
            except socket.timeout:
                print("⏰ No response from PS4 (connection may stay open)")
            except ConnectionResetError:
                print("📭 PS4 closed connection")

            # Keep socket open
            time.sleep(5)
            print("🔄 Check your PS4 for installation progress...")

        except Exception as e:
            print(f"❌ Error sending metadata: {e}")
        finally:
            if self.callback_socket:
                try:
                    self.callback_socket.close()
                    print("🔒 Callback socket closed")
                except:
                    pass

    def patch_payload(self):
        """Patch payload with correct IP/port"""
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

            print(f"✅ Patched payload: {self.pc_ip}:{self.callback_port} at offset {offset}")
            return bytes(payload_data)

        except Exception as e:
            print(f"❌ Error patching payload: {e}")
            return None

    def send_payload(self, payload):
        """Send payload to PS4"""
        try:
            with socket.create_connection((self.ps4_ip, 9090), timeout=10) as sock:
                print(f"📤 Sending {len(payload)} bytes to {self.ps4_ip}:9090")
                sock.sendall(payload)
            print("✅ Payload sent successfully")
            return True
        except ConnectionRefusedError:
            print("❌ Connection refused - GoldHEN not running?")
        except Exception as e:
            print(f"❌ Error sending payload: {e}")
        return False


if __name__ == "__main__":
    import sys

    pkg_file = sys.argv[1] if len(sys.argv) > 1 else "FPKGi_v1.00.0-release.pkg"
    installer = BGFTFixedInstaller()
    installer.install(pkg_file)