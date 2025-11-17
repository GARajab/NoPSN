import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from http.server import HTTPServer, SimpleHTTPRequestHandler
import webbrowser
import socket

# ---------------------------
# Helpers
# ---------------------------
def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"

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
        self.root.title("PS4 PKG Server — PS5 Style")
        self.root.geometry("750x600")
        self.root.configure(bg="#0D1B2A")  # PS5 dark blue

        self.directory = None
        self.server = None
        self.server_thread = None

        style_color = "#1B263B"
        text_color = "#E0E1DD"

        title = tk.Label(root, text="PS4/PS5 PKG Server", font=("Arial", 26, "bold"), bg="#0D1B2A", fg="#FFFFFF")
        title.pack(pady=15)

        # Directory
        self.dir_label = tk.Label(root, text="No directory selected", fg="#FF6B6B", bg="#0D1B2A")
        self.dir_label.pack(pady=5)

        tk.Button(root, text="Select PKG Folder", command=self.select_directory, bg=style_color, fg=text_color).pack(pady=5)

        # Port input
        port_frame = tk.Frame(root, bg="#0D1B2A")
        port_frame.pack(pady=5)
        tk.Label(port_frame, text="Port:", fg=text_color, bg="#0D1B2A").pack(side=tk.LEFT)
        self.port_entry = tk.Entry(port_frame, width=10)
        self.port_entry.insert(0, "8083")
        self.port_entry.pack(side=tk.LEFT, padx=5)

        # PKG List
        self.pkg_list = tk.Listbox(root, height=12, bg=style_color, fg=text_color, selectbackground="#415A77")
        self.pkg_list.pack(fill="both", expand=True, padx=20, pady=10)

        # Buttons
        tk.Button(root, text="Copy URL", command=self.copy_url, bg="#778DA9", fg="white").pack(pady=3)
        tk.Button(root, text="Open Folder", command=self.open_folder, bg="#778DA9", fg="white").pack(pady=3)

        tk.Button(root, text="Start Server", bg="#06D6A0", fg="black", command=self.start_server).pack(pady=5)
        tk.Button(root, text="Stop Server", bg="#EF476F", fg="white", command=self.stop_server).pack(pady=5)

    def select_directory(self):
        self.directory = filedialog.askdirectory()
        if self.directory:
            self.dir_label.config(text=self.directory, fg="#FFFFFF")
            self.refresh_pkg_list()

    def refresh_pkg_list(self):
        self.pkg_list.delete(0, tk.END)
        for f in os.listdir(self.directory):
            if f.endswith(".pkg"):
                self.pkg_list.insert(tk.END, f)

    def copy_url(self):
        idx = self.pkg_list.curselection()
        if not idx:
            messagebox.showerror("Error", "Select a PKG first")
            return

        filename = self.pkg_list.get(idx)
        ip = get_local_ip()
        port = self.port_entry.get()
        url = f"http://{ip}:{port}/{filename}"
        self.root.clipboard_clear()
        self.root.clipboard_append(url)
        messagebox.showinfo("Copied", f"URL copied:\n{url}")

    def open_folder(self):
        if self.directory:
            webbrowser.open(self.directory)

    def start_server(self):
        if not self.directory:
            messagebox.showerror("Error", "Select a PKG folder first")
            return

        try:
            port = int(self.port_entry.get())
        except:
            messagebox.showerror("Error", "Port must be a number")
            return

        os.chdir(self.directory)

        def run_server():
            try:
                self.server = HTTPServer(("", port), RangeRequestHandler)
                self.server.serve_forever()
            except OSError:
                messagebox.showerror("Error", f"Port {port} is already in use")

        self.server_thread = threading.Thread(target=run_server, daemon=True)
        self.server_thread.start()

        ip = get_local_ip()
        messagebox.showinfo("Server Running", f"Server started on port {port}\n\nUse in DPI:\nhttp://{ip}:{port}/<file>.pkg")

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