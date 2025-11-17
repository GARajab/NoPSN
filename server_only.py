#!/usr/bin/env python3
"""
server_only.py
High-reliability PKG server for PS4/PS5 DirectPackageInstaller (DPI).
Supports Range, threaded connections, small chunk streaming (16KB),
graceful handling of BrokenPipe errors and port reuse.
"""
import os
import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import socketserver

# Allow quick restart on same port
socketserver.TCPServer.allow_reuse_address = True

CHUNK_SIZE = 16 * 1024  # 16KB - PS4/PS5 friendly

class PKGHandler(SimpleHTTPRequestHandler):
    server_version = "PKGServer/1.0"

    def log_message(self, format, *args):
        print("%s - - [%s] %s" %
              (self.client_address[0],
               self.log_date_time_string(),
               format % args))

    def send_head(self):
        """Override to properly support Range requests and correct headers."""
        path = self.translate_path(self.path)
        if not os.path.isfile(path):
            return self.send_error(404, "File not found")

        file_size = os.path.getsize(path)
        self.range = None

        range_header = self.headers.get("Range")
        if range_header:
            # Expect: bytes=start-end  (we handle single-range)
            try:
                _, range_val = range_header.split("=")
                start_str, end_str = range_val.split("-")
                start = int(start_str) if start_str else 0
                end = int(end_str) if end_str else file_size - 1
                if start < 0:
                    start = 0
                if end >= file_size:
                    end = file_size - 1
                if start > end:
                    return self.send_error(416, "Requested Range Not Satisfiable")

                self.send_response(206)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                self.send_header("Content-Length", str(end - start + 1))
                self.end_headers()

                f = open(path, "rb")
                f.seek(start)
                self.range = (start, end)
                return f
            except Exception as e:
                # fallback to full-response below
                print("⚠️ Range parsing error:", e)

        # Full file response
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(file_size))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        return open(path, "rb")

    def copyfile(self, source, outputfile):
        """Stream using small chunks and handle client disconnects gracefully."""
        try:
            if self.range:
                start, end = self.range
                bytes_left = end - start + 1
                while bytes_left > 0:
                    to_read = min(CHUNK_SIZE, bytes_left)
                    chunk = source.read(to_read)
                    if not chunk:
                        break
                    outputfile.write(chunk)
                    bytes_left -= len(chunk)
            else:
                while True:
                    chunk = source.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    outputfile.write(chunk)
        except BrokenPipeError:
            # client closed connection early (PS4 may do this while probing) — ignore
            print("⚠️ Client closed connection early (BrokenPipe) — continuing.")
        except ConnectionResetError:
            print("⚠️ Connection reset by peer — continuing.")
        except Exception as e:
            print("⚠️ Unexpected streaming error:", e)

def run(port=8083, directory=None):
    if directory:
        os.chdir(directory)
    server = ThreadingHTTPServer(("", port), PKGHandler)
    print("\n==============================")
    print(f"🔥 PKG Server (server_only) running on port {port}")
    print(f"📁 Serving folder: {os.path.abspath(directory or os.getcwd())}")
    print("==============================\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopping server...")
        server.server_close()

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8083, help="Port to listen on")
    p.add_argument("--dir", type=str, default=None, help="Folder to serve (defaults to cwd)")
    args = p.parse_args()
    run(args.port, args.dir)
