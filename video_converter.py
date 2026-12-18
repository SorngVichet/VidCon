#!/usr/bin/env python3
"""
Video Converter
- Convert any video format (MKV, AVI, MOV, WEBM, FLV, WMV, ...) to MP4
- Convert video / MP4 to MP3 (audio only)
Requires: Python 3.8+ and FFmpeg (ffmpeg + ffprobe in PATH, or placed next to this file)
"""

import os
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

VIDEO_TYPES = [
    ("Video files", "*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm *.m4v *.mpg *.mpeg *.3gp *.ts *.mts *.ogv"),
    ("All files", "*.*"),
]

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def find_tool(name):
    """Find ffmpeg/ffprobe in PATH or next to the script."""
    exe = name + (".exe" if os.name == "nt" else "")
    folders = []
    if getattr(sys, "_MEIPASS", None):  # inside a PyInstaller bundle
        folders.append(sys._MEIPASS)
    folders.append(os.path.dirname(os.path.abspath(sys.argv[0])))
    for folder in folders:
        local = os.path.join(folder, exe)
        if os.path.isfile(local):
            return local
    return shutil.which(name)


def get_duration(ffprobe, path):
    try:
        out = subprocess.check_output(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            creationflags=CREATE_NO_WINDOW, text=True,
        )
        return float(out.strip())
    except Exception:
        return 0.0


def unique_path(path):
    """Avoid overwriting: file.mp4 -> file (1).mp4"""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{base} ({i}){ext}"):
        i += 1
    return f"{base} ({i}){ext}"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Video Converter  -  MP4 / MP3")
        self.geometry("760x560")
        self.minsize(680, 500)

        self.ffmpeg = find_tool("ffmpeg")
        self.ffprobe = find_tool("ffprobe")

        self.files = []
        self.mode = tk.StringVar(value="mp4")
        self.quality = tk.StringVar(value="Balanced")
        self.bitrate = tk.StringVar(value="192k")
        self.out_dir = tk.StringVar(value="")
        self.same_folder = tk.BooleanVar(value=True)
        self.cancel_flag = False
        self.proc = None
        self.worker = None

        self._build_ui()

        if not self.ffmpeg or not self.ffprobe:
            messagebox.showwarning(
                "FFmpeg not found",
                "FFmpeg was not found.\n\nInstall it and make sure 'ffmpeg' works in a terminal, "
                "or put ffmpeg.exe and ffprobe.exe in the same folder as this program.\n\n"
                "Download: https://ffmpeg.org/download.html",
            )

    # ---------------- UI ----------------
    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        # Files
        frm_files = ttk.LabelFrame(self, text="1. Files")
        frm_files.pack(fill="both", expand=True, **pad)

        btns = ttk.Frame(frm_files)
        btns.pack(fill="x", padx=6, pady=6)
        ttk.Button(btns, text="Add files...", command=self.add_files).pack(side="left")
        ttk.Button(btns, text="Remove selected", command=self.remove_selected).pack(side="left", padx=6)
        ttk.Button(btns, text="Clear", command=self.clear_files).pack(side="left")

        list_frame = ttk.Frame(frm_files)
        list_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.listbox = tk.Listbox(list_frame, selectmode="extended", height=8)
        sb = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        self.listbox.config(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # Options
        frm_opt = ttk.LabelFrame(self, text="2. Convert to")
        frm_opt.pack(fill="x", **pad)

        row1 = ttk.Frame(frm_opt)
        row1.pack(fill="x", padx=6, pady=6)
        ttk.Radiobutton(row1, text="MP4 (video)", variable=self.mode, value="mp4",
                        command=self._update_mode).pack(side="left")
        ttk.Radiobutton(row1, text="MP3 (audio only)", variable=self.mode, value="mp3",
                        command=self._update_mode).pack(side="left", padx=20)

        row2 = ttk.Frame(frm_opt)
        row2.pack(fill="x", padx=6, pady=(0, 6))
        ttk.Label(row2, text="Video quality:").pack(side="left")
        self.cb_quality = ttk.Combobox(row2, textvariable=self.quality, state="readonly", width=22,
                                       values=["Fast (smaller quality)", "Balanced", "High quality",
                                               "Copy (no re-encode, fastest)"])
        self.cb_quality.pack(side="left", padx=6)
        ttk.Label(row2, text="MP3 bitrate:").pack(side="left", padx=(20, 0))
        self.cb_bitrate = ttk.Combobox(row2, textvariable=self.bitrate, state="readonly", width=8,
                                       values=["128k", "192k", "256k", "320k"])
        self.cb_bitrate.pack(side="left", padx=6)
        self._update_mode()

        # Output
        frm_out = ttk.LabelFrame(self, text="3. Save to")
        frm_out.pack(fill="x", **pad)
        ttk.Checkbutton(frm_out, text="Same folder as the original file", variable=self.same_folder,
                        command=self._update_out).pack(anchor="w", padx=6, pady=(6, 0))
        row3 = ttk.Frame(frm_out)
        row3.pack(fill="x", padx=6, pady=6)
        self.ent_out = ttk.Entry(row3, textvariable=self.out_dir)
        self.ent_out.pack(side="left", fill="x", expand=True)
        self.btn_browse = ttk.Button(row3, text="Browse...", command=self.browse_out)
        self.btn_browse.pack(side="left", padx=6)
        self._update_out()

        # Progress
        frm_prog = ttk.Frame(self)
        frm_prog.pack(fill="x", **pad)
        self.lbl_status = ttk.Label(frm_prog, text="Ready")
        self.lbl_status.pack(anchor="w")
        self.pb_file = ttk.Progressbar(frm_prog, maximum=100)
        self.pb_file.pack(fill="x", pady=(2, 4))
        self.pb_total = ttk.Progressbar(frm_prog, maximum=100)
        self.pb_total.pack(fill="x")

        # Buttons
        frm_btn = ttk.Frame(self)
        frm_btn.pack(fill="x", padx=10, pady=(0, 10))
        self.btn_start = ttk.Button(frm_btn, text="Start converting", command=self.start)
        self.btn_start.pack(side="left")
        self.btn_cancel = ttk.Button(frm_btn, text="Cancel", command=self.cancel, state="disabled")
        self.btn_cancel.pack(side="left", padx=6)

    def _update_mode(self):
        is_mp4 = self.mode.get() == "mp4"
        self.cb_quality.config(state="readonly" if is_mp4 else "disabled")
        self.cb_bitrate.config(state="disabled" if is_mp4 else "readonly")

    def _update_out(self):
        state = "disabled" if self.same_folder.get() else "normal"
        self.ent_out.config(state=state)
        self.btn_browse.config(state=state)

    # ---------------- File list ----------------
    def add_files(self):
        paths = filedialog.askopenfilenames(title="Select video files", filetypes=VIDEO_TYPES)
        for p in paths:
            if p not in self.files:
                self.files.append(p)
                self.listbox.insert("end", p)

    def remove_selected(self):
        for i in reversed(self.listbox.curselection()):
            self.listbox.delete(i)
            del self.files[i]

    def clear_files(self):
        self.listbox.delete(0, "end")
        self.files.clear()

    def browse_out(self):
        d = filedialog.askdirectory(title="Choose output folder")
        if d:
            self.out_dir.set(d)

    # ---------------- Conversion ----------------
    def build_cmd(self, src, dst, mode):
        cmd = [self.ffmpeg, "-y", "-hide_banner", "-i", src, "-progress", "pipe:1", "-nostats"]
        if mode == "mp3":
            cmd += ["-vn", "-map", "0:a:0?", "-c:a", "libmp3lame", "-b:a", self.bitrate.get()]
        else:
            q = self.quality.get()
            if q.startswith("Copy"):
                cmd += ["-map", "0:v:0?", "-map", "0:a:0?", "-c", "copy", "-movflags", "+faststart"]
            else:
                preset, crf = {"Fast": ("veryfast", "28"), "Balanced": ("medium", "23"),
                               "High": ("slow", "18")}[q.split()[0]]
                cmd += ["-map", "0:v:0?", "-map", "0:a:0?",
                        "-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
        cmd.append(dst)
        return cmd

    def start(self):
        if not self.ffmpeg or not self.ffprobe:
            messagebox.showerror("FFmpeg missing", "FFmpeg is not installed or not found.")
            return
        if not self.files:
            messagebox.showinfo("No files", "Please add at least one file.")
            return
        if not self.same_folder.get() and not self.out_dir.get():
            messagebox.showinfo("Output folder", "Please choose an output folder.")
            return
        self.cancel_flag = False
        self.btn_start.config(state="disabled")
        self.btn_cancel.config(state="normal")
        self.worker = threading.Thread(target=self.run_all, daemon=True)
        self.worker.start()

    def cancel(self):
        self.cancel_flag = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def ui(self, fn):
        self.after(0, fn)

    def run_all(self):
        mode = self.mode.get()
        ext = ".mp3" if mode == "mp3" else ".mp4"
        total = len(self.files)
        ok, failed, outputs = 0, [], []

        for idx, src in enumerate(list(self.files), 1):
            if self.cancel_flag:
                break
            name = os.path.basename(src)
            out_folder = os.path.dirname(src) if self.same_folder.get() else self.out_dir.get()
            dst = unique_path(os.path.join(out_folder, os.path.splitext(name)[0] + ext))
            # never write over the source itself
            if os.path.abspath(dst) == os.path.abspath(src):
                dst = unique_path(os.path.join(out_folder, os.path.splitext(name)[0] + "_converted" + ext))

            self.ui(lambda i=idx, n=name: self.lbl_status.config(text=f"[{i}/{total}] Converting: {n}"))
            self.ui(lambda: self.pb_file.config(value=0))

            duration = get_duration(self.ffprobe, src)
            try:
                self.proc = subprocess.Popen(
                    self.build_cmd(src, dst, mode),
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, creationflags=CREATE_NO_WINDOW,
                )
                err_buf = []
                threading.Thread(target=lambda p=self.proc: err_buf.append(p.stderr.read()),
                                 daemon=True).start()

                for line in self.proc.stdout:
                    m = re.match(r"out_time_(?:us|ms)=(\d+)", line.strip())
                    if m and duration > 0:
                        secs = int(m.group(1)) / 1_000_000
                        pct = min(100, secs / duration * 100)
                        self.ui(lambda p=pct, i=idx: (self.pb_file.config(value=p),
                                                      self.pb_total.config(value=((i - 1) + p / 100) / total * 100)))
                self.proc.wait()

                if self.cancel_flag:
                    if os.path.exists(dst):
                        os.remove(dst)
                    break
                if self.proc.returncode == 0:
                    ok += 1
                    outputs.append(dst)
                else:
                    failed.append(name)
                    if os.path.exists(dst):
                        os.remove(dst)
            except Exception as e:
                failed.append(f"{name} ({e})")

            self.ui(lambda i=idx: self.pb_total.config(value=i / total * 100))

        self.ui(lambda: self.finish(ok, failed, outputs))

    def finish(self, ok, failed, outputs):
        self.btn_start.config(state="normal")
        self.btn_cancel.config(state="disabled")
        if self.cancel_flag:
            self.lbl_status.config(text="Cancelled")
            return
        self.pb_file.config(value=100)
        self.lbl_status.config(text=f"Done: {ok} succeeded, {len(failed)} failed")
        msg = f"Finished.\n\nSucceeded: {ok}\nFailed: {len(failed)}"
        if failed:
            msg += "\n\nFailed files:\n" + "\n".join(failed)
        messagebox.showinfo("Done", msg)
        if outputs:
            self.open_folder(os.path.dirname(outputs[-1]))

    @staticmethod
    def open_folder(path):
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            pass


if __name__ == "__main__":
    App().mainloop()
