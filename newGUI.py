#!/usr/bin/env python3
"""
gui_server.py
Tkinter GUI wrapper around the threaded PKG server.
Gold buttons (#D4AF37) with white text; Copy URL; Open Folder; Port change.
"""
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import socket
import webbrowser
import socketserver

socketserver.TCPServer.allow_reuse_address = True
CHUNK_SIZE = 16 * 1024

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"

class RangeHandler(SimpleHTTPRequestHandler):
    server_version = "PKGServer/1.0"
    def log_message(self, format, *args):
        print("%s - - [%s] %s" %
              (self.client_address[0],
               self.log_date_time_string(),
               format % args))

    def send_head(self):
        path = self.translate_path(self.path)
        if not os.path.isfile(path):
            return self.send_error(404, "File not found")
        file_size = os.path.getsize(path)
        self.range = None
        range_header = self.headers.get("Range")
        if range_header:
            try:
                _, range_val = range_header.split("=")
                start_str, end_str = range_val.split("-")
                start = int(start_str) if start_str else 0
                end = int(end_str) if end_str else file_size - 1
                if start < 0: start = 0
                if end >= file_size: end = file_size - 1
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
                print("⚠️ Range parse error:", e)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(file_size))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        return open(path, "rb")

    def copyfile(self, source, outputfile):
        try:
            if self.range:
                start, end = self.range
                remaining = end - start + 1
                while remaining > 0:
                    to_read = min(CHUNK_SIZE, remaining)
                    chunk = source.read(to_read)
                    if not chunk: break
                    outputfile.write(chunk)
                    remaining -= len(chunk)
            else:
                while True:
                    chunk = source.read(CHUNK_SIZE)
                    if not chunk: break
                    outputfile.write(chunk)
        except BrokenPipeError:
            print("⚠️ Client closed connection early (BrokenPipe) — ignoring.")
        except Exception as e:
            print("⚠️ Stream error:", e)

class PKGServerGUI:
    def __init__(self, root):
        self.root = root
        root.title("PKG Server — PS5 Style")
        root.geometry("760x560")
        root.configure(bg="#0D1B2A")

        self.directory = None
        self.server = None
        self.server_thread = None

        gold = "#D4AF37"
        white = "#FFFFFF"
        style_color = "#1B263B"
        text_color = "#E0E1DD"

        tk.Label(root, text="PS4/PS5 PKG Server", font=("Arial", 22, "bold"), bg="#0D1B2A", fg=white).pack(pady=12)
        self.dir_label = tk.Label(root, text="No directory selected", fg="#FF6B6B", bg="#0D1B2A")
        self.dir_label.pack()

        tk.Button(root, text="Select PKG Folder", command=self.select_directory, bg=style_color, fg=text_color, width=20).pack(pady=6)

        port_frame = tk.Frame(root, bg="#0D1B2A")
        port_frame.pack(pady=6)
        tk.Label(port_frame, text="Port:", fg=text_color, bg="#0D1B2A").pack(side=tk.LEFT)
        self.port_entry = tk.Entry(port_frame, width=10)
        self.port_entry.insert(0, "8083")
        self.port_entry.pack(side=tk.LEFT, padx=6)

        self.pkg_list = tk.Listbox(root, height=12, bg=style_color, fg=text_color, selectbackground="#415A77")
        self.pkg_list.pack(fill="both", expand=True, padx=18, pady=10)

        btn_frame = tk.Frame(root, bg="#0D1B2A")
        btn_frame.pack(pady=6)
        tk.Button(btn_frame, text="Copy URL", command=self.copy_url, bg=gold, fg=white, width=12).pack(side=tk.LEFT, padx=6)
        tk.Button(btn_frame, text="Open Folder", command=self.open_folder, bg=gold, fg=white, width=12).pack(side=tk.LEFT, padx=6)
        tk.Button(btn_frame, text="Start Server", command=self.start_server, bg=gold, fg=white, width=12).pack(side=tk.LEFT, padx=6)
        tk.Button(btn_frame, text="Stop Server", command=self.stop_server, bg=gold, fg=white, width=12).pack(side=tk.LEFT, padx=6)

    def select_directory(self):
        d = filedialog.askdirectory()
        if d:
            self.directory = d
            self.dir_label.config(text=self.directory, fg="#FFFFFF")
            self.refresh_pkg_list()

    def refresh_pkg_list(self):
        self.pkg_list.delete(0, tk.END)
        for f in os.listdir(self.directory or "."):
            if f.lower().endswith(".pkg"):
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
                server = ThreadingHTTPServer(("", port), RangeHandler)
                print(f"🚀 Server running on port {port}; serving: {os.getcwd()}")
                server.serve_forever()
            except OSError as e:
                messagebox.showerror("Server error", str(e))

        self.server_thread = threading.Thread(target=run_server, daemon=True)
        self.server_thread.start()
        ip = get_local_ip()
        messagebox.showinfo("Server Running", f"Server started on port {port}\n\nUse in DPI:\nhttp://{ip}:{port}/<file>.pkg")

    def stop_server(self):
        # Note: thread uses ThreadingHTTPServer instance local to run_server; simplest to instruct user to close app to stop,
        # but we can attempt to shutdown by opening a dummy connection if more advanced control required.
        messagebox.showinfo("Stop Server", "To stop the GUI server, close the app. (Or implement server shutdown handle.)")

if __name__ == "__main__":
    root = tk.Tk()
    app = PKGServerGUI(root)
    root.mainloop()
