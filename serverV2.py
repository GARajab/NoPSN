import os
from http.server import HTTPServer, SimpleHTTPRequestHandler

class FullFileRequestHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        path = self.translate_path(self.path)
        if not os.path.isfile(path):
            return super().send_head()

        file_size = os.path.getsize(path)

        # Always send full file
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", file_size)
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

        # Open the file and store for copyfile
        self.range = None
        return open(path, "rb")

    def copyfile(self, source, outputfile):
        # Full file copy using buffer, like your original code
        buffer_size = 64 * 1024
        try:
            while True:
                chunk = source.read(buffer_size)
                if not chunk:
                    break
                outputfile.write(chunk)
        except BrokenPipeError:
            pass        

def run(server_class=HTTPServer, handler_class=FullFileRequestHandler):
    server = server_class(("", 8083), handler_class)
    print("🚀 Serving PKG files on port 8083...")
    server.serve_forever()

if __name__ == "__main__":
    run()
