"""Visual editor for the image layers in LovePetConfig."""

from io import BytesIO
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4

from PIL import Image, ImageOps, ImageTk

from role_layers import LAYER_DIRECTORY, MAX_LAYER_BYTES, MAX_LAYERS, RANGES, read_layer_image, validate_layer_image, validate_layers


class LayerEditor:
    def __init__(self, parent, layers, assets, cover, on_save):
        self.layers = [dict(layer) for layer in layers]
        self.assets = dict(assets)
        self.on_save = on_save
        self.selected = None
        self.images = {}
        self.photos = []
        self.drag_offset = None
        self.cover = self.decode(cover) if cover else None
        if self.cover:
            self.cover.putalpha(self.cover.getchannel("A").point(lambda alpha: round(alpha * .68)))
        self.guide_size = None
        self.guide_image = None
        self.window = tk.Toplevel(parent)
        self.window.title("LuvPet · 图层与贴纸")
        self.window.transient(parent)
        self.window.minsize(740, 540)
        self.window.geometry("900x630")

        frame = ttk.Frame(self.window, padding=14)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)
        ttk.Label(frame, text="图层与贴纸", font=("Microsoft YaHei UI", 15, "bold")).grid(sticky="w")
        self.canvas = tk.Canvas(frame, background="#f7edf2", highlightthickness=0)
        self.canvas.grid(row=1, column=0, sticky="nsew", pady=(10, 0), padx=(0, 14))
        self.canvas.bind("<Configure>", lambda _event: self.draw())
        self.canvas.bind("<Button-1>", self.start_drag)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", lambda _event: self.end_drag())
        ttk.Label(frame, text="封面用于定位参考，可拖动选中的图层。").grid(row=2, column=0, sticky="w", pady=(8, 0))

        inspector = ttk.Frame(frame)
        inspector.grid(row=1, column=1, sticky="ns", pady=(10, 0))
        inspector.columnconfigure(1, weight=1)
        self.stack = ttk.Treeview(inspector, columns=("plane",), show="tree headings", height=6, selectmode="browse")
        self.stack.heading("#0", text="图层")
        self.stack.heading("plane", text="叠放")
        self.stack.column("#0", width=178)
        self.stack.column("plane", width=55, anchor="center")
        self.stack.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.stack.bind("<<TreeviewSelect>>", self.select)
        tools = ttk.Frame(inspector)
        tools.grid(row=1, column=0, columnspan=2, sticky="w", pady=8)
        for label, command in (("添加", self.add), ("换图", self.replace), ("删除", self.remove),
                               ("上移", lambda: self.move(1)), ("下移", lambda: self.move(-1))):
            ttk.Button(tools, text=label, width=5, command=command).pack(side="left", padx=(0, 3))

        fields = (("name", "名称"), ("plane", "叠放"), ("x", "横向 %"), ("y", "纵向 %"),
                  ("width", "宽度 %"), ("rotation", "旋转 °"), ("opacity", "不透明度 %"))
        self.values = {key: tk.StringVar(self.window) for key, _ in fields}
        self.properties = []
        for row, (key, label) in enumerate(fields, 2):
            ttk.Label(inspector, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
            if key == "plane":
                widget = ttk.Combobox(inspector, textvariable=self.values[key], values=("角色后方", "角色前方"), state="readonly", width=15)
                widget.bind("<<ComboboxSelected>>", lambda _event: self.update_fields())
            else:
                widget = ttk.Entry(inspector, textvariable=self.values[key], width=17)
                widget.bind("<Return>", lambda _event: self.update_fields(True))
                widget.bind("<FocusOut>", lambda _event: self.update_fields())
            widget.grid(row=row, column=1, sticky="ew", pady=3)
            self.properties.append(widget)
        self.visible = tk.BooleanVar(self.window)
        self.visibility = ttk.Checkbutton(inspector, text="初始可见", variable=self.visible, command=self.update_fields)
        self.visibility.grid(row=9, column=1, sticky="w", pady=(5, 0))
        self.layer_id = tk.StringVar(self.window)
        ttk.Label(inspector, text="编号").grid(row=10, column=0, sticky="w", pady=(5, 0))
        ttk.Entry(inspector, textvariable=self.layer_id, state="readonly", width=17).grid(row=10, column=1, sticky="ew", pady=(5, 0))
        toolbar = ttk.Frame(frame)
        toolbar.grid(row=2, column=1, sticky="e", pady=(8, 0))
        ttk.Button(toolbar, text="取消", command=self.window.destroy).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="使用图层", command=self.save).pack(side="left")
        self.rebuild(self.layers[-1]["id"] if self.layers else None)
        self.window.grab_set()

    @staticmethod
    def decode(data):
        with Image.open(BytesIO(data)) as image:
            image.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
            return image.convert("RGBA")

    def rebuild(self, identifier=None):
        self.stack.delete(*self.stack.get_children())
        for layer in sorted(reversed(self.layers), key=lambda layer: layer["plane"] != "front"):
            self.stack.insert("", "end", iid=layer["id"], text=layer["name"], values=("前方" if layer["plane"] == "front" else "后方",))
        if identifier:
            self.stack.selection_set(identifier)
            self.stack.see(identifier)
        self.select()

    def select(self, _event=None):
        selection = self.stack.selection()
        self.selected = next((layer for layer in self.layers if layer["id"] in selection), None)
        self.fill_fields()
        self.draw()

    def fill_fields(self):
        layer = self.selected
        for widget in self.properties:
            widget.configure(state=("readonly" if isinstance(widget, ttk.Combobox) else "normal") if layer else "disabled")
        self.visibility.configure(state="normal" if layer else "disabled")
        for key, value in self.values.items():
            if not layer:
                value.set("")
            elif key == "plane":
                value.set("角色前方" if layer[key] == "front" else "角色后方")
            elif key == "name":
                value.set(layer[key])
            else:
                value.set(f"{layer[key] * (1 if key == 'rotation' else 100):.4g}")
        self.visible.set(bool(layer and layer["visible"]))
        self.layer_id.set(layer["id"] if layer else "")

    def update_fields(self, show_error=False):
        if not self.selected:
            return True
        name = self.values["name"].get().strip()
        try:
            if not name or len(name) > 128:
                raise ValueError
            values = {key: float(self.values[key].get()) / (1 if key == "rotation" else 100) for key in RANGES}
            if any(not low <= values[key] <= high for key, (low, high) in RANGES.items()):
                raise ValueError
        except ValueError:
            if show_error:
                messagebox.showerror("图层参数", "请填写名称和有效数值。位置 −200% 至 300%，宽度 1% 至 300%，旋转 ±180°，不透明度 0% 至 100%。", parent=self.window)
            return False
        self.selected.update(values, name=name, visible=self.visible.get(),
                             plane="front" if self.values["plane"].get() == "角色前方" else "behind")
        self.stack.item(self.selected["id"], text=name, values=("前方" if self.selected["plane"] == "front" else "后方",))
        self.draw()
        return True

    def image_file(self):
        filename = filedialog.askopenfilename(parent=self.window, title="选择图层图片",
                                              filetypes=(("图片", "*.png *.jpg *.jpeg *.webp"),))
        if not filename:
            return None
        try:
            path = Path(filename)
            data = read_layer_image(path)
            validate_layer_image(data, path.suffix[1:].lower())
            return path, data
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            messagebox.showerror("无法添加图片", str(error), parent=self.window)
            return None

    def set_image(self, layer, picked):
        path, data = picked
        asset = LAYER_DIRECTORY + uuid4().hex + path.suffix.lower()
        used = {item["asset"] for item in self.layers if item is not layer}
        if len(data) + sum(len(self.assets[name]) for name in used) > MAX_LAYER_BYTES:
            messagebox.showerror("图层素材", "全部图层图片不能超过 32 MiB。", parent=self.window)
            return False
        self.assets = {name: self.assets[name] for name in used}
        self.assets[asset] = data
        layer["asset"] = asset
        return True

    def add(self):
        if len(self.layers) >= MAX_LAYERS:
            messagebox.showinfo("图层素材", f"最多可添加 {MAX_LAYERS} 层。", parent=self.window)
            return
        picked = self.image_file()
        if not picked:
            return
        layer = dict(id=uuid4().hex[:12], name=picked[0].stem[:128], plane="front", visible=True,
                     x=.5, y=.5, width=.3, rotation=0, opacity=1)
        if self.set_image(layer, picked):
            self.layers.append(layer)
            self.rebuild(layer["id"])

    def replace(self):
        if not self.selected:
            return
        picked = self.image_file()
        if picked and self.set_image(self.selected, picked):
            self.draw()

    def remove(self):
        if self.selected:
            index = self.layers.index(self.selected)
            self.layers.pop(index)
            self.rebuild(self.layers[min(index, len(self.layers) - 1)]["id"] if self.layers else None)

    def move(self, direction):
        if not self.selected:
            return
        index = self.layers.index(self.selected)
        neighbor = next((i for i in range(index + direction, len(self.layers) if direction > 0 else -1, direction)
                         if self.layers[i]["plane"] == self.selected["plane"]), None)
        if neighbor is not None:
            self.layers[index], self.layers[neighbor] = self.layers[neighbor], self.layers[index]
            self.rebuild(self.selected["id"])

    def draw(self):
        self.canvas.delete("all")
        self.photos.clear()
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if min(w, h) < 40:
            return
        guide = self.cover.size if self.cover else (3, 4)
        factor = min((w - 28) / guide[0], (h - 28) / guide[1])
        size = max(1, round(guide[0] * factor)), max(1, round(guide[1] * factor))
        left, top = (w - size[0]) / 2, (h - size[1]) / 2
        self.reference = left, top, *size
        self.canvas.create_rectangle(left, top, left + size[0], top + size[1], fill="#fffbfd", outline="#dbc8d2")
        for layer in self.layers:
            if layer["plane"] == "behind":
                self.draw_layer(layer)
        if self.cover:
            if self.guide_size != size:
                self.guide_size = size
                self.guide_image = ImageOps.contain(self.cover, size)
            self.add_photo(self.guide_image, w / 2, h / 2)
        for layer in self.layers:
            if layer["plane"] == "front":
                self.draw_layer(layer)
        if self.selected:
            center_x, center_y = self.center(self.selected)
            self.canvas.create_oval(center_x-5, center_y-5, center_x+5, center_y+5, fill="#ad547d", outline="white", tags=("layer:" + self.selected["id"],))

    def center(self, layer):
        x, y, w, h = self.reference
        return x + w * layer["x"], y + h * layer["y"]

    def add_photo(self, image, x, y, tag=""):
        photo = ImageTk.PhotoImage(image, master=self.canvas)
        self.photos.append(photo)
        self.canvas.create_image(x, y, image=photo, tags=(tag,) if tag else ())

    def draw_layer(self, layer):
        if not layer["visible"] or not layer["opacity"]:
            return
        asset = layer["asset"]
        if asset not in self.images:
            self.images[asset] = self.decode(self.assets[asset])
        image = self.images[asset]
        size = max(1, round(self.reference[2] * layer["width"]))
        factor = min(size / image.width, 2400 / max(image.size))
        image = image.resize((max(1, round(image.width * factor)), max(1, round(image.height * factor))), Image.Resampling.BILINEAR)
        if layer["rotation"]:
            image = image.rotate(-layer["rotation"], expand=True, resample=Image.Resampling.BILINEAR)
        image.putalpha(image.getchannel("A").point(lambda alpha: round(alpha * layer["opacity"])))
        self.add_photo(image, *self.center(layer), tag="layer:" + layer["id"])

    def start_drag(self, event):
        if not hasattr(self, "reference"):
            return
        for item in reversed(self.canvas.find_overlapping(event.x, event.y, event.x, event.y)):
            tag = next((value for value in self.canvas.gettags(item) if value.startswith("layer:")), None)
            if tag:
                self.stack.selection_set(tag.split(":", 1)[1])
                self.select()
                break
        else:
            return
        x, y = self.center(self.selected)
        self.drag_offset = event.x - x, event.y - y

    def drag(self, event):
        if self.selected is None or self.drag_offset is None:
            return
        x, y, w, h = self.reference
        dx, dy = self.drag_offset
        self.selected.update(x=max(-2, min(3, (event.x - dx - x) / w)), y=max(-2, min(3, (event.y - dy - y) / h)))
        self.fill_fields()
        self.draw()

    def end_drag(self):
        self.drag_offset = None

    def save(self):
        if self.update_fields(True):
            _, used = validate_layers(self.layers)
            self.on_save(self.layers, {key: self.assets[key] for key in used})
            self.window.destroy()
