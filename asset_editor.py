"""Windows asset inventory and replacement staging view."""

from io import BytesIO
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from workshop_assets import checked_replacement, detected_extension, extract_asset, include_override, inspect_assets, read_asset


class AssetEditor:
    def __init__(self, root, source, draft, on_save):
        context = inspect_assets(source)
        entries, mapping, contents = context.__enter__()
        window = tk.Toplevel(root)
        window.title("LuvPet · 素材工作台")
        window.minsize(780, 510)
        window.transient(root)
        window.grab_set()
        window.protocol("WM_DELETE_WINDOW", window.destroy)
        window.bind("<Destroy>", lambda event: context.__exit__(None, None, None) if event.widget is window else None)
        base = dict(draft[0]) if draft else {}
        overrides = dict(draft[1]) if draft else dict(mapping)
        assets = dict(draft[2]) if draft else dict(contents)
        chosen = None
        photo = None
        frame = ttk.Frame(window, padding=14)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1, minsize=360)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(1, weight=1)
        query = tk.StringVar(window)
        ttk.Entry(frame, textvariable=query).grid(row=0, column=0, sticky="ew", padx=(0, 10), pady=(0, 8))
        mode = tk.StringVar(window, "LuvPet 扩展")
        modes = ttk.Combobox(frame, textvariable=mode, values=("LuvPet 扩展", "工坊底包"), state="readonly")
        modes.grid(row=0, column=1, sticky="w", pady=(0, 8))
        inventory = ttk.Treeview(frame, columns=("scope", "bytes"), height=15, selectmode="browse")
        inventory.heading("#0", text="包内路径")
        inventory.heading("scope", text="位置")
        inventory.heading("bytes", text="大小")
        inventory.column("#0", width=202, minwidth=110)
        inventory.column("scope", width=65, stretch=False)
        inventory.column("bytes", width=72, stretch=False, anchor="e")
        inventory.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        scrollbar = ttk.Scrollbar(inventory, command=inventory.yview)
        scrollbar.pack(side="right", fill="y")
        inventory.configure(yscrollcommand=scrollbar.set)
        preview = tk.Canvas(frame, background="#fcf4f8", highlightthickness=0, width=350, height=330)
        preview.grid(row=1, column=1, sticky="nsew")
        status = tk.StringVar(window, "输入路径或文件名筛选素材")
        ttk.Label(frame, textvariable=status, wraplength=680).grid(row=2, column=0, columnspan=2, sticky="w", pady=(7, 0))
        controls = ttk.Frame(frame)
        controls.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        keys = list(entries)

        def show():
            nonlocal chosen, photo
            selection = inventory.selection()
            chosen = keys[int(selection[0])] if selection else None
            preview.delete("all")
            photo = None
            if chosen is None:
                return
            entry = entries[chosen]
            member = chosen[1]
            data = base.get(member) if mode.get() == "工坊底包" else assets.get(overrides.get(member))
            replaced = data is not None
            try:
                data = data if replaced else read_asset(entry, 8 * 1024 * 1024)
                file_type = detected_extension(data)
                status.set(f"{member}  ·  {file_type.removeprefix('.') or '原始数据'}  ·  {entry[1].file_size:,} B"
                           + ("  ·  已替换" if replaced else ""))
                if file_type in (".jpg", ".png", ".webp"):
                    with Image.open(BytesIO(data)) as image:
                        image.thumbnail((max(50, preview.winfo_width() - 30), max(50, preview.winfo_height() - 30)))
                        photo = ImageTk.PhotoImage(image, master=preview)
                    preview.create_image(preview.winfo_width() / 2, preview.winfo_height() / 2, image=photo)
                elif file_type in (".json", ".mtn") or member.lower().endswith((".txt", ".md")):
                    preview.create_text(12, 12, anchor="nw", width=max(50, preview.winfo_width() - 24),
                                        text=data[:5000].decode("utf-8-sig", errors="replace"), fill="#4d3545")
                else:
                    preview.create_text(14, 16, anchor="nw", text="可提取到本地查看或试听", fill="#684f60")
            except (ValueError, OSError, Image.DecompressionBombError) as error:
                status.set(f"{member}  ·  {error}")

        def populate(*_args):
            inventory.delete(*inventory.get_children())
            key = query.get().strip().casefold()
            for index, (scope, name) in enumerate(keys):
                if key not in name.casefold():
                    continue
                inventory.insert("", "end", iid=str(index), text=name,
                                 values=(scope, f"{entries[(scope, name)][1].file_size:,}"))
            show()

        def extract():
            if chosen is None:
                return
            entry = entries[chosen]
            suffix = detected_extension(read_asset(entry, 1024))
            name = Path(chosen[1])
            filename = filedialog.asksaveasfilename(parent=window, initialfile=(name.stem + suffix) if suffix else name.name)
            if filename:
                try:
                    extract_asset(entry, filename)
                except OSError as error:
                    messagebox.showerror("提取素材", str(error), parent=window)

        def replace():
            if chosen is None:
                return
            entry = entries[chosen]
            original = detected_extension(read_asset(entry, 1024))
            if not entry[3] or not original:
                messagebox.showinfo("替换素材", "可替换 WPK 内嵌模型的贴图、动作、表情、语音等已识别资源。", parent=window)
                return
            filename = filedialog.askopenfilename(parent=window, title="选择替换素材")
            if not filename:
                return
            try:
                extension, data = checked_replacement(original, filename)
                if mode.get() == "工坊底包":
                    if extension != original:
                        raise ValueError("工坊底包替换须保持原文件格式。")
                    base[chosen[1]] = data
                else:
                    include_override(overrides, assets, chosen[1], extension, data)
                show()
            except (OSError, ValueError) as error:
                messagebox.showerror("替换素材", str(error), parent=window)

        def restore():
            if chosen is not None:
                if mode.get() == "工坊底包":
                    base.pop(chosen[1], None)
                else:
                    name = overrides.pop(chosen[1], None)
                    assets.pop(name, None)
                show()

        def save():
            on_save((base, overrides, assets))
            window.destroy()

        for label, action in (("提取原素材", extract), ("替换素材", replace), ("移除替换", restore), ("使用改动", save)):
            ttk.Button(controls, text=label, command=action).pack(side="left", padx=(0, 6))
        query.trace_add("write", populate)
        modes.bind("<<ComboboxSelected>>", lambda _event: show())
        inventory.bind("<<TreeviewSelect>>", lambda _event: show())
        populate()
