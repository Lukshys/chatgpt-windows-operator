"""Owner-side Setup dialog for file and Explorer permissions."""

import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import pywintypes

from folder_grants import FolderGrants, SCOPES


LABELS = ("Browse names and file metadata", "Read text files", "Create folders and text files",
          "Edit or restore text files", "Copy supported files", "Move or rename supported files",
          "Navigate in a dedicated Explorer tab", "Open selected text documents in Notepad")


def folder_permissions(parent, control, current_binding):
    grants = FolderGrants(control)
    dialog = tk.Toplevel(parent)
    dialog.title("Windows Operator folder permissions")
    dialog.transient(parent)
    panel = ttk.Frame(dialog, padding=14)
    panel.pack(fill="both", expand=True)
    alias, directory = tk.StringVar(), tk.StringVar()
    active = ttk.Combobox(panel, state="readonly", values=grants.aliases())
    ttk.Label(panel, text="Folder trust applies to the paired connection and is separate from app permissions.",
              wraplength=530).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
    ttk.Label(panel, text="Existing folder trust").grid(row=1, column=0, sticky="w")
    active.grid(row=1, column=1, sticky="ew", pady=3)
    ttk.Label(panel, text="Folder alias").grid(row=2, column=0, sticky="w")
    ttk.Entry(panel, textvariable=alias).grid(row=2, column=1, sticky="ew", pady=3)
    ttk.Label(panel, text="Local folder").grid(row=3, column=0, sticky="w")
    ttk.Entry(panel, textvariable=directory, state="readonly", width=39).grid(row=3, column=1, sticky="ew", pady=3)

    def choose():
        path = filedialog.askdirectory(parent=dialog, mustexist=True)
        if path:
            directory.set(path)

    ttk.Button(panel, text="Browse", command=choose).grid(row=3, column=2, padx=5)
    flags = {name: tk.BooleanVar(value=name == "browse") for name in SCOPES}
    for row, (name, label) in enumerate(zip(SCOPES, LABELS, strict=True), start=4):
        ttk.Checkbutton(panel, text=label, variable=flags[name]).grid(row=row, column=1, sticky="w")
    panel.columnconfigure(1, weight=1)

    def show_existing(_):
        alias.set(active.get())
        directory.set("")
        for flag in flags.values():
            flag.set(False)
        try:
            grant, _ = grants.get(active.get(), current_binding())
        except (OSError, ValueError, sqlite3.Error):
            return
        directory.set(grant["path"])
        for name in grant["scopes"]:
            flags[name].set(True)

    def trust():
        try:
            binding = current_binding()
            if not binding:
                messagebox.showinfo("Folder permissions", "Pair ChatGPT before saving folder trust.", parent=dialog)
                return
            chosen = [name for name, flag in flags.items() if flag.get()]
            if not alias.get() or not directory.get() or not chosen:
                raise ValueError("incomplete_folder_permissions")
            duration = simpledialog.askinteger("Trust folder", "How many days should these folder permissions last?",
                                               initialvalue=7, minvalue=1, maxvalue=30, parent=dialog)
            if duration is not None:
                grants.issue(alias.get().strip(), directory.get(), chosen, binding, duration)
                active.configure(values=grants.aliases())
                active.set(alias.get().strip())
                messagebox.showinfo("Folder permissions", "Signed folder trust saved.", parent=dialog)
        except (OSError, ValueError, sqlite3.Error, pywintypes.error):
            messagebox.showerror("Folder permissions", "Choose an ordinary local folder, a lower-case alias and "
                                 "its permissions. Make sure emergency stop is clear.", parent=dialog)

    def revoke():
        if active.get():
            try:
                grants.revoke(active.get())
                active.configure(values=grants.aliases())
                active.set("")
                alias.set("")
                directory.set("")
            except sqlite3.Error:
                messagebox.showerror("Folder permissions", "Folder trust could not be revoked.", parent=dialog)

    active.bind("<<ComboboxSelected>>", show_existing)
    ttk.Button(panel, text="Trust folder", command=trust).grid(row=12, column=1, sticky="w", pady=9)
    ttk.Button(panel, text="Revoke folder trust", command=revoke).grid(row=12, column=2, sticky="e", pady=9)
