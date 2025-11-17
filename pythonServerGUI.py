import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from http.server import HTTPServer, SimpleHTTPRequestHandler

# ---------------------------
# Range Request Handler
# ---------------------------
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

        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", file_size)
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self.range = None
        return open(path, "rb")

    def copyfile(self, source, outputfile):
        if self.range:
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

# ---------------------------
# Main GUI App
# ---------------------------
class PKGServerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("PS4 DirectPackageInstaller PKG Server")
        self.root.geometry("600x400")

        self.directory = None
        self.server = None
        self.server_thread = None

        title = tk.Label(root, text="PS4 PKG Server", font=("Arial", 20, "bold"))
        title.pack(pady=10)

        self.dir_label = tk.Label(root, text="No directory selected", fg="red")
        self.dir_label.pack(pady=5)

        select_btn = tk.Button(root, text="Select PKG Folder", command=self.select_directory)
        select_btn.pack(pady=5)

        self.pkg_list = tk.Listbox(root, height=10)
        self.pkg_list.pack(fill="both", expand=True, padx=20, pady=10)

        start_btn = tk.Button(root, text="Start Server", bg="green", fg="white", command=self.start_server)
        start_btn.pack(pady=5)

        stop_btn = tk.Button(root, text="Stop Server", bg="red", fg="white", command=self.stop_server)
        stop_btn.pack(pady=5)

    def select_directory(self):
        self.directory = filedialog.askdirectory()
        if self.directory:
            self.dir_label.config(text=self.directory, fg="black")
            self.refresh_pkg_list()

    def refresh_pkg_list(self):
        self.pkg_list.delete(0, tk.END)
        for f in os.listdir(self.directory):
            if f.endswith(".pkg"):
                self.pkg_list.insert(tk.END, f)

    def start_server(self):
        if not self.directory:
            messagebox.showerror("Error", "Please select a PKG folder first")
            return

        os.chdir(self.directory)

        def run_server():
            self.server = HTTPServer(("", 8083), RangeRequestHandler)
            self.server.serve_forever()

        self.server_thread = threading.Thread(target=run_server, daemon=True)
        self.server_thread.start()

        messagebox.showinfo("Server Running", "Server started on port 8083\nUse in DPI: http://<your-ip>:8083/<file.pkg>")

    def stop_server(self):
        if self.server:
            self.server.shutdown()
            self.server = None
            messagebox.showinfo("Server Stopped", "Server has been stopped")

# ---------------------------
# Run App
# ---------------------------
if __name__ == "__main__":
    root = tk.Tk()
    app = PKGServerGUI(root)
    root.mainloop()
