import os
from http.server import HTTPServer, SimpleHTTPRequestHandler

class RangeRequestHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        path = self.translate_path(self.path)
        if not os.path.isfile(path):
            return super().send_head()

        file_size = os.path.getsize(path)

        if "Range" in self.headers:
            try:
                range_header = self.headers["Range"]
                bytes_range = range_header.replace("bytes=", "")
                start, end = bytes_range.split("-")
                start = int(start)
                end = int(end) if end else file_size - 1

                self.send_response(206)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                self.send_header("Content-Length", end - start + 1)
                self.end_headers()

                f = open(path, "rb")
                f.seek(start)
                self.range = (start, end)
                return f
            except:
                pass

        # Normal full-file response
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", file_size)
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self.range = None
        return open(path, "rb")

    def copyfile(self, source, outputfile):
        if getattr(self, "range", None):
            start, end = self.range
            source.seek(start)
            bytes_to_send = end - start + 1
            buffer_size = 64 * 1024

            while bytes_to_send > 0:
                chunk = source.read(min(buffer_size, bytes_to_send))
                if not chunk:
                    break
                outputfile.write(chunk)
                bytes_to_send -= len(chunk)
        else:
            super().copyfile(source, outputfile)

def run(server_class=HTTPServer, handler_class=RangeRequestHandler):
    server = server_class(("", 8083), handler_class)
    print("🚀 Serving PKG files on port 8083...")
    server.serve_forever()

if __name__ == "__main__":
    run()
