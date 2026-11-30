"""Windows interface for the offline role builder."""

import json
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from role_builder import describe_catalog, verify
from viewer_formats import (PORTABLE_FORMAT, convert_package, create_authored_package, create_workshop_base, create_workshop_project, inspect_source,
                            read_workshop_layers, strip_control)


FORMATS = (("LPK 角色包", "*.lpk"), ("WPK 角色包", "*.wpk"))


def launch():
    root = tk.Tk()
    root.title("LuvPet · 制作工具")
    root.minsize(720, 420)
    root.resizable(True, True)
    frame = ttk.Frame(root, padding=18)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)
    frame.rowconfigure(6, weight=1)
    source = tk.StringVar()
    output = tk.StringVar()
    preview = tk.StringVar()
    controls = tk.StringVar()
    package_format = tk.StringVar(value="WPK")
    status = tk.StringVar(value="等待选择素材文件夹或角色包")
    results = SimpleQueue()
    actions = []
    layer_drafts = {}
    asset_drafts = {}
    layer_summary = tk.StringVar(value="")

    def source_changed(*_args):
        layer_summary.set("" if source.get().strip() not in layer_drafts else f"已编辑 {len(layer_drafts[source.get().strip()][0])} 层")

    source.trace_add("write", source_changed)

    def choose_folder():
        directory = filedialog.askdirectory(parent=root, title="选择整理好的角色素材文件夹")
        if directory:
            source.set(directory)
            suggest(Path(directory).name, Path(directory).parent)

    def choose_package():
        file = filedialog.askopenfilename(parent=root, title="选择角色包或 LuvPet 分享包",
                                          filetypes=(("支持的包", "*.lpk *.wpk"), *FORMATS))
        if file:
            path = Path(file)
            source.set(file)
            package_format.set(path.suffix[1:].upper())
            suggest(path.stem + "-mobile", path.parent)

    def choose_source_model():
        file = filedialog.askopenfilename(parent=root, title="选择 Cubism 源模型",
                                          filetypes=(("Cubism 模型", "*.model3.json *.model.json"),))
        if file:
            path = Path(file)
            source.set(file)
            package_format.set("WPK")
            suggest(path.name.rsplit(".model", 1)[0], path.parent)

    def suggest(name, directory):
        output.set(str(directory / (name + "." + package_format.get().lower())))

    def update_format(_event):
        if output.get():
            output.set(str(Path(output.get()).with_suffix("." + package_format.get().lower())))

    def choose_output():
        suffix = "." + package_format.get().lower()
        current = (Path(output.get()) if output.get() else Path("role")).with_suffix(suffix)
        selected_format = tuple(item for item in FORMATS if item[1] == "*" + suffix)
        file = filedialog.asksaveasfilename(parent=root, title="选择角色包保存位置", filetypes=selected_format,
                                            initialdir=current.parent, initialfile=current.name, defaultextension=suffix)
        if file:
            output.set(file)
            if Path(file).suffix.lower() in {".lpk", ".wpk"}:
                package_format.set(Path(file).suffix[1:].upper())

    def choose_preview():
        file = filedialog.askopenfilename(parent=root, title="选择 WPK 封面",
                                           filetypes=(("PNG 或 JPG 图片", "*.png *.jpg *.jpeg"),))
        if file:
            preview.set(file)

    def choose_controls():
        file = filedialog.askopenfilename(parent=root, title="选择 LuvPet 控制配置", filetypes=(("JSON 配置", "*.json"),))
        if file:
            controls.set(file)

    ttk.Label(frame, text="来源").grid(row=0, column=0, sticky="w", pady=4)
    ttk.Entry(frame, textvariable=source).grid(row=0, column=1, sticky="ew", padx=8)
    buttons = ttk.Frame(frame)
    buttons.grid(row=0, column=2, sticky="e")
    ttk.Button(buttons, text="素材文件夹", command=choose_folder).pack(side="left", padx=(0, 4))
    ttk.Button(buttons, text="源模型", command=choose_source_model).pack(side="left", padx=(0, 4))
    ttk.Button(buttons, text="角色包", command=choose_package).pack(side="left")
    ttk.Label(frame, text="输出文件").grid(row=1, column=0, sticky="w", pady=4)
    ttk.Entry(frame, textvariable=output).grid(row=1, column=1, sticky="ew", padx=8)
    output_picker = ttk.Frame(frame)
    output_picker.grid(row=1, column=2, sticky="e")
    formats = ttk.Combobox(output_picker, textvariable=package_format, values=("LPK", "WPK"), state="readonly", width=5)
    formats.bind("<<ComboboxSelected>>", update_format)
    formats.pack(side="left", padx=(0, 4))
    ttk.Button(output_picker, text="浏览", command=choose_output).pack(side="left")
    ttk.Label(frame, text="WPK 封面").grid(row=2, column=0, sticky="w", pady=4)
    ttk.Entry(frame, textvariable=preview).grid(row=2, column=1, sticky="ew", padx=8)
    ttk.Button(frame, text="浏览", command=choose_preview).grid(row=2, column=2, sticky="e")
    ttk.Label(frame, text="工坊触控").grid(row=3, column=0, sticky="w", pady=4)
    ttk.Entry(frame, textvariable=controls).grid(row=3, column=1, sticky="ew", padx=8)
    ttk.Button(frame, text="浏览", command=choose_controls).grid(row=3, column=2, sticky="e")
    ttk.Label(frame, text="LuvPet 扩展").grid(row=4, column=0, sticky="w", pady=4)
    ttk.Label(frame, textvariable=layer_summary).grid(row=4, column=1, sticky="w", padx=8)
    editors = ttk.Frame(frame)
    editors.grid(row=4, column=2, sticky="e")
    edit_button = ttk.Button(editors, text="图层与贴纸", command=lambda: process("layers"))
    edit_button.pack(side="left", padx=(0, 4))
    actions.append(edit_button)

    def edit_assets():
        key = source.get().strip()
        if not key:
            return
        try:
            from asset_editor import AssetEditor
            AssetEditor(root, Path(key), asset_drafts.get(key), lambda draft: asset_drafts.__setitem__(key, draft))
        except (OSError, ValueError, KeyError, ImportError) as error:
            messagebox.showerror("素材工作台", str(error), parent=root)

    asset_button = ttk.Button(editors, text="素材工作台", command=edit_assets)
    asset_button.pack(side="left")
    actions.append(asset_button)

    row = ttk.Frame(frame)
    row.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(12, 8))
    log = tk.Text(frame, height=9, wrap="word", state="disabled")
    log.grid(row=6, column=0, columnspan=3, sticky="nsew")
    ttk.Label(frame, textvariable=status).grid(row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))

    def process(operation):
        writes_file = operation in {"strip", "create", "base"}
        if not source.get().strip() or writes_file and not output.get().strip():
            messagebox.showinfo("角色包制作", "请选择来源和所需的输出位置。", parent=root)
            return
        source_key = source.get().strip()
        original = Path(source_key)
        target = Path(output.get().strip())
        source_model = original.name.lower().endswith((".model3.json", ".model.json"))
        if source_model and operation != "base":
            messagebox.showinfo("角色包制作", "先为源模型选择封面并制作工坊底包。", parent=root)
            return
        if ((original.is_file() and not source_model and original.suffix.lower() not in {".lpk", ".wpk"})
                or (writes_file and target.suffix.lower() not in {".lpk", ".wpk"})):
            messagebox.showinfo("角色包制作", "请选择 WPK 或 LPK。", parent=root)
            return
        cover = Path(preview.get().strip()) if preview.get().strip() else None
        custom = Path(controls.get().strip()) if controls.get().strip() else None
        if operation == "base" and target.suffix.lower() != ".wpk":
            messagebox.showinfo("制作工坊底包", "请将输出格式选为 WPK。", parent=root)
            return
        if writes_file and target.exists() and not messagebox.askyesno("替换文件", "输出文件已存在，是否替换？", parent=root):
            return
        draft = layer_drafts.get(source_key)
        asset_draft = asset_drafts.get(source_key)
        for button in actions:
            button.configure(state="disabled")
        status.set("处理中…")

        def work():
            try:
                if operation == "inspect":
                    detail = inspect_source(original)
                    result = (describe_catalog(detail) if detail.get("format") == PORTABLE_FORMAT
                              else json.dumps(detail, ensure_ascii=False, indent=2))
                    results.put((True, result))
                elif operation == "layers":
                    layers, assets, image = read_workshop_layers(original)
                    if draft is not None:
                        layers, assets = draft
                    results.put((True, (layers, assets, image)))
                elif operation == "base":
                    if asset_draft and asset_draft[0]:
                        from workshop_assets import replace_workshop_assets
                        replace_workshop_assets(original, target, asset_draft[0])
                    elif original.is_dir():
                        create_authored_package(original, target, cover)
                    elif original.suffix.lower() == ".lpk":
                        create_workshop_base(original, target, cover)
                    elif source_model:
                        create_workshop_project(original, target, cover)
                    else:
                        strip_control(original, target)
                    results.put((True, f"已制作工坊底包\n{target.resolve()}"))
                elif operation == "strip":
                    results.put((True, f"已导出通用底包\n{strip_control(original, target)}"))
                else:
                    if original.is_dir():
                        raise ValueError("请先制作工坊底包，再进行 LuvPet 配置")
                    else:
                        extension_cover = None if draft is not None or original.suffix.lower() == ".wpk" else cover
                        convert_package(original, target, preview=extension_cover, controls=custom, layers=draft,
                                        overrides=asset_draft[1:] if asset_draft is not None else None)
                        built = target.resolve()
                    catalog = verify(built)
                    results.put((True, f"{describe_catalog(catalog)}\n{built}"))
            except Exception as error:
                results.put((False, str(error)))

        def receive():
            try:
                success, detail = results.get_nowait()
            except Empty:
                root.after(100, receive)
                return
            status.set("已完成" if success else "请检查素材和配置")
            for button in actions:
                button.configure(state="normal")
            if success and operation == "layers":
                try:
                    from layer_editor import LayerEditor
                    def save_layers(layers, assets):
                        layer_drafts[source_key] = layers, assets
                        source_changed()
                    LayerEditor(root, *detail, save_layers)
                    return
                except (OSError, ValueError, ImportError) as error:
                    detail = str(error)
                    status.set("无法打开图层编辑器")
            if success and operation == "base":
                source.set(str(target.resolve()))
                preview.set("")
                controls.set("")
                suggest(target.stem + "-LuvPet", target.resolve().parent)
            log.configure(state="normal")
            log.delete("1.0", "end")
            log.insert("1.0", detail)
            log.configure(state="disabled")

        Thread(target=work, daemon=True).start()
        root.after(100, receive)

    for label, operation in (("读取角色包", "inspect"), ("制作工坊底包", "base"),
                             ("制作配置包", "create"), ("导出通用底包", "strip")):
        button = ttk.Button(row, text=label, command=lambda current=operation: process(current))
        button.pack(side="left", padx=(0, 8))
        actions.append(button)
    root.mainloop()
