import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import role_builder as roles
from migrate_libraries import merge_outfits
from viewer_formats import (
    convert_package, create_workshop_base, create_workshop_project, inspect_source, read_workshop_layers, strip_control,
    workshop_cover_precedes_model,
)
from workshop_native import canonical_model, workshop_recipe


class NativeWorkshopTests(unittest.TestCase):
    def test_parameter_drag_matches_ex_studio_export(self):
        first = {"Name": "drag", "Id": "drag_x", "HitArea": "prop", "Type": 0, "Axis": 0,
                 "MinValue": 0, "MaxValue": 1, "Factor": 1 / 450, "LockParam": True,
                 "Enabled": True, "Weight": 1, "EndMtn": "snap"}
        second = {**first, "Type": 1, "Factor": -.02, "Enabled": False, "Weight": .5}
        root = {"FileReferences": {}, "Controllers": {"ParamHit": {"Enabled": True, "Items": [first, second]}}}
        result = canonical_model(root, {})["Controllers"]["ParamHit"]["Items"]
        self.assertEqual(result[0], {"Name": "drag", "Id": "drag_x", "HitArea": "prop", "Axis": 0,
                                     "MinValue": 0.0, "MaxValue": 1.0, "Factor": .00222222228,
                                     "ReleaseType": 0, "LockParam": True, "EndMtn": "snap"})
        self.assertEqual({key: result[1][key] for key in ("Type", "Enabled", "Weight", "Factor")},
                         {"Type": 1, "Enabled": False, "Weight": .5, "Factor": -.02})
        self.assertEqual(first["Factor"], 1 / 450)


    def test_native_cover_source_matches_ex_studio_outer_member_order(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "test.model3.json"
            model.write_text(json.dumps({
                "Version": 3,
                "FileReferences": {"Moc": "test.moc3"},
                "Options": {"Name": "Test"},
            }), encoding="utf-8")
            (root / "test.moc3").write_bytes(b"test model geometry")
            cover = root / "test.png"
            Image.new("RGBA", (8, 8), (25, 50, 200, 255)).save(cover)
            for case, details, expected in (
                ("camera", {}, [".png", ".lpk", ".json"]),
                ("file", {"preview_first": False}, [".lpk", ".png", ".json"]),
            ):
                with self.subTest(case=case):
                    output = root / (case + ".wpk")
                    create_workshop_project(model, output, cover, native_workshop=True, workshop_details=details)
                    self.assertEqual(workshop_cover_precedes_model(output), case == "camera")
                    with zipfile.ZipFile(output) as archive:
                        names = archive.namelist()
                        self.assertEqual([Path(name).suffix for name in names], expected)
                        self.assertEqual(archive.read(next(name for name in names if name.endswith(".png"))), cover.read_bytes())

    def test_native_recipe_preserves_separate_config_timestamp(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "test.model3.json"
            definition = {"Version": 3, "FileReferences": {"Moc": "test.moc3"}}
            model.write_text(json.dumps(definition), encoding="utf-8")
            (root / "test.moc3").write_bytes(b"test model geometry")
            cover = root / "test.png"
            Image.new("RGBA", (8, 8), (25, 50, 200, 255)).save(cover)
            recipe = {
                **workshop_recipe(model, definition, "Test"),
                "exportTime": "2026-11-26T22:53:10",
                "configTime": "2026-11-26T22:53:12",
            }
            for case, config_time in (("independent", 12), ("fallback", 10)):
                with self.subTest(case=case):
                    parameters = dict(recipe)
                    if case == "fallback":
                        parameters.pop("configTime")
                    output = root / (case + ".wpk")
                    create_workshop_project(model, output, cover, exstudio_recipe=parameters)
                    with zipfile.ZipFile(output) as archive:
                        info = {Path(member.filename).suffix: member.date_time for member in archive.infolist()}
                    self.assertEqual(info[".lpk"], (2026, 11, 26, 22, 53, 10))
                    self.assertEqual(info[".json"], (2026, 11, 26, 22, 53, config_time))


class PackageProtocolTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "authoring"
        self.write("role.json", roles.json_bytes({"id": "test", "name": "测试", "game": "游戏", "group": "分组"}))
        self.write("001__常服.model3.json", roles.json_bytes({"Version": 3, "FileReferences": {
            "Moc": "old.moc3", "Textures": ["assets/model.png"],
        }}))
        self.write("renames.json", roles.json_bytes({"old.moc3": "assets/model.moc3"}))
        self.write("assets/model.moc3", b"MOC3 test fixture")
        self.write("assets/model.png", b"test texture")
        self.write("assets/motions/001/001__挥手__body-left.motion3.json", roles.json_bytes({"Meta": {"Duration": 2}}))
        self.write("assets/expressions/001/001__开心.exp3.json", roles.json_bytes({"Parameters": []}))
        self.write("assets/voices/001__问候.wav", b"test audio")
        self.write("assets/voices/001__问候.txt", "你好。".encode())

    def write(self, path, data):
        target = self.source / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def test_layer_extension_roundtrips_and_leaves_workshop_members_intact(self):
        from PIL import Image

        image = BytesIO()
        Image.new("RGBA", (48, 64), (200, 80, 155, 132)).save(image, "PNG")
        png = image.getvalue()
        cover = self.root / "cover.png"
        cover.write_bytes(png)
        native_lpk = self.root / "native.lpk"
        with zipfile.ZipFile(native_lpk, "w") as archive:
            archive.writestr(roles.VIEWER_META, roles.json_bytes({"type": "STD2_0", "id": "sample", "name": "测试", "encrypt": False}))
            archive.writestr("model.model3.json", "{}")
            archive.writestr("old.png", png)
        base = create_workshop_base(native_lpk, self.root / "base.wpk", cover)
        asset = "assets/layers/sticker.png"
        layer = {"id": "sticker", "name": "贴纸", "asset": asset, "plane": "front", "visible": True,
                 "x": .45, "y": .52, "width": .3, "rotation": 14, "opacity": .8}
        control = self.root / "touch.json"
        touch = {"model.model3.json": {"areas": [{"id": "box", "name": "开关贴纸", "box": [0, 0, 1, 1],
                                                "type": "layer", "item": "sticker"}]}}
        control.write_bytes(roles.json_bytes({"touch": touch}))
        output = self.root / "extended.wpk"
        alternate_texture = BytesIO()
        Image.new("RGBA", (48, 64), (30, 60, 90, 255)).save(alternate_texture, "PNG")
        replacement = "assets/overrides/texture.png"
        overrides = {"old.png": replacement}
        convert_package(base, output, controls=control, layers=([layer], {asset: png}),
                        overrides=(overrides, {replacement: alternate_texture.getvalue()}))
        alternate = self.root / "extended.zip"
        convert_package(output, alternate)
        self.assertEqual(read_workshop_layers(alternate), ([layer], {asset: png}, png))
        self.assertEqual(roles.verify(alternate)["touch"], touch)
        self.assertEqual(roles.verify(alternate)["overrides"], overrides)
        stripped = strip_control(alternate, self.root / "stripped.wpk")
        with zipfile.ZipFile(base) as original, zipfile.ZipFile(output) as enhanced, zipfile.ZipFile(stripped) as plain:
            self.assertEqual(plain.namelist(), original.namelist())
            for name in original.namelist():
                self.assertEqual(plain.read(name), original.read(name))
                self.assertEqual(enhanced.read(name), original.read(name))
                self.assertEqual(enhanced.getinfo(name).compress_type, zipfile.ZIP_STORED)
            changed = self.root / "changed.wpk"
            with zipfile.ZipFile(changed, "w") as invalid:
                for name in enhanced.namelist():
                    invalid.writestr(name, enhanced.read(name) if not name.endswith(asset) else png + b"modified")
        with self.assertRaisesRegex(ValueError, "校验失败"):
            roles.verify(changed)
        with self.assertRaisesRegex(ValueError, "图层素材缺失"):
            convert_package(base, self.root / "missing.wpk", layers=([layer], {}))
        from workshop_assets import replace_workshop_assets
        native = replace_workshop_assets(base, self.root / "native-edit.wpk", {"old.png": alternate_texture.getvalue()})
        with zipfile.ZipFile(native) as bundle:
            self.assertFalse(any("LovePetConfig/" in name for name in bundle.namelist()))
            lpk = next(name for name in bundle.namelist() if name.endswith(".lpk"))
            with zipfile.ZipFile(BytesIO(bundle.read(lpk))) as edited:
                self.assertEqual(edited.read("old.png"), alternate_texture.getvalue())

    def test_all_containers_and_roundtrip(self):
        self.write("preview.png", b"\x89PNG\r\n\x1a\ncover")
        expected = None
        for extension in ("zip", "lpk", "wpk"):
            bundle, catalog = roles.build(self.source, self.root / f"role.{extension}")
            expected = expected or catalog
            self.assertEqual(roles.verify(bundle), expected)
            self.assertEqual(inspect_source(bundle)["format"], roles.FORMAT)
            self.assertEqual(inspect_source(bundle)["version"], roles.CONTROL_VERSION)
            with zipfile.ZipFile(bundle) as archive:
                self.assertFalse(any("runtime/" in name for name in archive.namelist()))
        output = self.root / "again.zip"
        convert_package(self.root / "role.wpk", output)
        self.assertEqual(roles.verify(output), expected)
        self.assertEqual(expected["costumes"][0]["actions"][0]["categories"], ["body", "left"])
        self.assertEqual(expected["voices"][0]["caption"], "你好。")

    def test_native_event_edit_and_config_copy_are_independent(self):
        from PIL import Image
        from workshop_editor import run

        model = self.source / "001__常服.model3.json"
        source = roles.read_json(model)
        source["FileReferences"]["Moc"] = "assets/model.moc3"
        model.write_bytes(roles.json_bytes(source))
        original = model.read_bytes()
        cover = self.root / "cover.png"
        Image.new("RGBA", (8, 8)).save(cover)
        edited = {**source, "HitAreas": [{"Name": "透视区", "Id": "mesh", "Motion": "Tick2", "IgnoreVisibility": True}]}
        edited["FileReferences"]["Motions"] = {"Tick2": [{"Name": "提示", "Text": "两分钟"}]}
        native = self.root / "native.wpk"
        loose = self.root / "root-layout.wpk"
        enhanced = self.root / "enhanced.wpk"
        run({"operation": "export", "mode": "base", "source": str(model), "output": str(native),
             "preview": str(cover), "edits": {model.name: edited}})
        self.assertEqual(model.read_bytes(), original)
        with zipfile.ZipFile(native) as base, zipfile.ZipFile(loose, "w") as flat:
            for member in base.namelist():
                flat.writestr(member.split("/", 1)[1], base.read(member))
        run({"operation": "export", "mode": "extension", "source": str(loose), "output": str(enhanced)})
        self.assertTrue(roles.verify(enhanced)["touch"][model.name]["areas"][0]["ignoreVisibility"])
        with zipfile.ZipFile(native) as base, zipfile.ZipFile(enhanced) as configured:
            for member in base.namelist():
                self.assertEqual(base.read(member), configured.read(member))
        reedited = self.root / "reedited.wpk"
        run({"operation": "export", "mode": "base", "source": str(loose), "output": str(reedited),
             "edits": {model.name: source}})
        with zipfile.ZipFile(native) as base, zipfile.ZipFile(reedited) as changed:
            self.assertEqual(base.namelist(), changed.namelist())
        stripped = strip_control(enhanced, self.root / "base-only.wpk")
        with zipfile.ZipFile(native) as base, zipfile.ZipFile(stripped) as replay:
            self.assertEqual({name: base.read(name) for name in base.namelist()},
                             {name: replay.read(name) for name in replay.namelist()})
        with self.assertRaisesRegex(ValueError, "请选择|另一个输出文件"):
            run({"operation": "export", "mode": "extension", "source": str(native), "output": str(native)})

    def test_tool_exports_standalone_lpk_from_viewerex_json_and_wpk(self):
        from PIL import Image
        from workshop_editor import run

        parent = self.source / "model0.json"
        child = self.source / "model1.json"
        refs = {"Moc": "assets/model.moc3", "Textures": ["assets/model.png"]}
        child.write_bytes(roles.json_bytes({"Version": 3, "FileReferences": refs}))
        model = {"Version": 3, "FileReferences": {**refs, "Motions": {"Start": [{"Command": "add_submodel model1.json"}]}}}
        parent.write_bytes(roles.json_bytes(model))
        self.assertEqual(run({"operation": "inspect", "source": str(parent)}),
                         {"format": "Cubism 3+", "name": "model0.json", "motionGroups": 1, "hitAreas": 0})
        cover = self.root / "cover.png"
        Image.new("RGBA", (8, 8)).save(cover)
        workshop = self.root / "export.wpk"
        direct_lpk = self.root / "direct.lpk"
        exported_lpk = self.root / "edited.lpk"
        run({"operation": "export", "mode": "base", "source": str(parent), "output": str(workshop), "preview": str(cover)})
        run({"operation": "export", "mode": "base", "source": str(parent), "output": str(direct_lpk)})
        model["FileReferences"]["Motions"]["Start"][0]["Text"] = "字幕"
        run({"operation": "export", "mode": "base", "source": str(workshop), "output": str(exported_lpk),
             "edits": {parent.name: model}})
        with zipfile.ZipFile(direct_lpk) as direct, zipfile.ZipFile(exported_lpk) as edited:
            self.assertEqual(set(direct.namelist()), set(edited.namelist()))
            self.assertEqual(json.loads(edited.read(parent.name)), model)
            self.assertEqual(json.loads(edited.read(roles.VIEWER_META))["encrypt"], "false")
            for name in set(direct.namelist()) - {parent.name}:
                self.assertEqual(edited.read(name), direct.read(name))

    def test_spine_workshop_export_preserves_atlas_pages_and_animation_names(self):
        from PIL import Image
        from workshop_editor import run

        model = self.source / "spine.json"
        config = {"type": 9, "skeleton": "skeleton.skel", "atlases": [{"atlas": "model.atlas",
                  "tex_names": ["model", "model2"], "textures": ["assets/model.png", "assets/page2.png"]}],
                  "motions": {"idle": [{"file": "anim.idle", "sound": "voices/hello.wav"}]}}
        model.write_bytes(roles.json_bytes(config))
        (self.source / "skeleton.skel").write_bytes(b"skeleton bytes")
        (self.source / "model.atlas").write_text("model.png\n\nmodel2.png\n", encoding="utf-8")
        (self.source / "assets/page2.png").write_bytes((self.source / "assets/model.png").read_bytes())
        voices = self.source / "voices"
        voices.mkdir(exist_ok=True)
        (voices / "hello.wav").write_bytes(b"RIFF\0\0\0\0WAVE")
        cover = self.root / "cover.png"
        Image.new("RGBA", (8, 8)).save(cover)
        wpk = self.root / "spine.wpk"
        lpk = self.root / "spine.lpk"
        run({"operation": "export", "mode": "base", "source": str(model), "output": str(wpk), "preview": str(cover)})
        with zipfile.ZipFile(wpk) as archive:
            index = next(name for name in archive.namelist() if name.endswith("/config.json"))
            self.assertEqual(json.loads(archive.read(index))["type"], 7)
        run({"operation": "export", "mode": "base", "source": str(wpk), "output": str(lpk)})
        with zipfile.ZipFile(lpk) as archive:
            self.assertEqual(json.loads(archive.read(model.name)), config)
            for name in ("skeleton.skel", "model.atlas", "assets/model.png", "assets/page2.png", "voices/hello.wav"):
                self.assertEqual(archive.read(name), (self.source / name).read_bytes())
        self.assertEqual(run({"operation": "model", "source": str(wpk), "member": model.name}),
                         {"config": config, "slotIds": []})

        config["skeleton"] = "skeleton.json"
        model.write_bytes(roles.json_bytes(config))
        (self.source / "skeleton.json").write_bytes(roles.json_bytes({"slots": [
            {"name": "body"}, {"name": "accessory"}, {"name": "body"}, {},
        ]}))
        run({"operation": "export", "mode": "base", "source": str(model), "output": str(lpk)})
        for source in (model, lpk):
            self.assertEqual(run({"operation": "model", "source": str(source), "member": model.name}),
                             {"config": config, "slotIds": ["body", "accessory"]})

    def test_authoring_zip_with_one_wrapper(self):
        from workshop_editor import run

        info = run({"operation": "inspect", "source": str(self.source)})
        self.assertEqual((info["format"], info["costumes"], info["voices"]), ("素材文件夹", 1, 1))
        asset_zip = self.root / "source.zip"
        with zipfile.ZipFile(asset_zip, "w") as archive:
            for path in self.source.rglob("*"):
                if path.is_file():
                    archive.write(path, f"role/{path.relative_to(self.source).as_posix()}")
        self.assertEqual(inspect_source(asset_zip)["format"], "按协议整理的素材 ZIP")
        converted = self.root / "publish.lpk"
        convert_package(asset_zip, converted)
        self.assertEqual(roles.verify(converted)["id"], "test")

    def test_removable_control_extension(self):
        bundle, catalog = roles.build(self.source, self.root / "full.lpk", split=True)
        self.assertEqual(inspect_source(bundle)["version"], roles.CONTROL_VERSION)
        self.assertTrue(catalog["costumes"][0]["actions"][0]["file"].startswith(roles.CONTROL_DIR))
        self.assertTrue(catalog["voices"][0]["file"].startswith(roles.CONTROL_DIR))
        archive = self.root / "full.zip"
        self.assertEqual(convert_package(bundle, archive), catalog)
        base = strip_control(archive, self.root / "base.lpk")
        with zipfile.ZipFile(archive) as full, zipfile.ZipFile(base) as stripped:
            expected = {name for name in full.namelist() if not name.startswith(roles.CONTROL_DIR)}
            self.assertEqual(expected, {roles.VIEWER_META, "001__常服.model3.json", "assets/model.moc3", "assets/model.png"})
            self.assertEqual(expected, set(stripped.namelist()))
            for name in expected:
                self.assertEqual(full.read(name), stripped.read(name), name)
        self.assertEqual(inspect_source(base)["format"], "STD2_0")

    def test_workshop_control_is_outside_unchanged_lpk(self):
        self.write("preview.png", b"\x89PNG\r\n\x1a\ncover")
        full, catalog = roles.build(self.source, self.root / "full.wpk", split=True)
        converted = self.root / "converted.wpk"
        self.assertEqual(convert_package(full, converted), catalog)
        base = strip_control(full, self.root / "base.wpk")
        with zipfile.ZipFile(full) as enhanced, zipfile.ZipFile(base) as stripped:
            config = next(name for name in enhanced.namelist() if name.endswith("/config.json"))
            prefix = config.removesuffix("config.json")
            metadata = json.loads(enhanced.read(config))
            workshop = [prefix + metadata["previewFile"], prefix + metadata["lpkFile"], config]
            self.assertEqual(enhanced.namelist()[:3], workshop)
            self.assertEqual(stripped.namelist(), workshop)
            for name in workshop:
                self.assertEqual(enhanced.read(name), stripped.read(name), name)
                self.assertEqual(enhanced.getinfo(name).compress_type, zipfile.ZIP_STORED)
                self.assertEqual(stripped.getinfo(name).compress_type, zipfile.ZIP_STORED)
            self.assertIn(prefix + roles.CONTROL_MANIFEST, enhanced.namelist())
        with zipfile.ZipFile(converted) as repacked:
            self.assertEqual(repacked.namelist()[:3], workshop)
        self.assertEqual(inspect_source(base)["format"], "STD2_0")

    def test_read_and_upgrade_old_runtime_packages(self):
        core = "runtime/live2dcubismcore.min.js"
        runtime = b"test runtime"
        sha = hashlib.sha256(runtime).hexdigest()
        self.write(core, runtime)
        with patch.dict(roles.RUNTIME, {core: sha}):
            legacy, _ = roles.build(self.source, self.root / "legacy.zip", split=False)
            self.assertEqual(inspect_source(legacy)["version"], roles.VERSION)
            current, _ = roles.build(self.source, self.root / "current.lpk")
            with zipfile.ZipFile(current) as archive:
                files = {name: archive.read(name) for name in archive.namelist()}
            manifest = json.loads(files[roles.CONTROL_MANIFEST])
            manifest["version"] = roles.LEGACY_CONTROL_VERSION
            manifest["files_sha256"][roles.CONTROL_DIR + core] = sha
            files[roles.CONTROL_DIR + core] = runtime
            files[roles.CONTROL_MANIFEST] = roles.json_bytes(manifest)
            legacy_control = self.root / "legacy-control.lpk"
            roles.write_archive(legacy_control, files)
            self.assertEqual(inspect_source(legacy_control)["version"], roles.LEGACY_CONTROL_VERSION)
            for source in (legacy, legacy_control):
                upgraded = self.root / "upgraded.lpk"
                self.assertEqual(convert_package(source, upgraded), roles.verify(current))
                self.assertEqual(inspect_source(upgraded)["version"], roles.CONTROL_VERSION)
                with zipfile.ZipFile(upgraded) as archive:
                    self.assertFalse(any("runtime/" in name for name in archive.namelist()))
            manifest["version"] = roles.CONTROL_VERSION
            files[roles.CONTROL_MANIFEST] = roles.json_bytes(manifest)
            invalid = self.root / "runtime-in-current.lpk"
            roles.write_archive(invalid, files)
            with self.assertRaisesRegex(ValueError, "角色包内不允许此文件"):
                roles.verify(invalid)

    def test_workshop_conversion_keeps_native_lpk_and_binds_it_to_control(self):
        self.write("preview.png", b"\x89PNG\r\n\x1a\ncover")
        original, _ = roles.build(self.source, self.root / "old.wpk")
        base = strip_control(original, self.root / "workshop.wpk")
        result = self.root / "enhanced.wpk"
        self.assertTrue(convert_package(base, result)["nativeWorkshop"])
        stripped = strip_control(result, self.root / "stripped.wpk")
        config = self.root / "tampered.wpk"
        with zipfile.ZipFile(base) as native, zipfile.ZipFile(result) as enhanced, zipfile.ZipFile(stripped) as plain:
            members = native.namelist()
            self.assertEqual(enhanced.namelist()[:len(members)], members)
            self.assertEqual(plain.namelist(), members)
            for name in members:
                self.assertEqual(enhanced.read(name), native.read(name))
                self.assertEqual(plain.read(name), native.read(name))
                self.assertEqual(enhanced.getinfo(name).compress_type, zipfile.ZIP_STORED)
            with zipfile.ZipFile(config, "w") as broken:
                for name in enhanced.namelist():
                    payload = enhanced.read(name)
                    broken.writestr(name, payload + b"\n" if name.endswith("/config.json") else payload)
        with self.assertRaisesRegex(ValueError, "工坊配置、LPK 或控制目录校验失败"):
            roles.verify(config)

    def test_workshop_accepts_author_defined_touch_regions(self):
        self.write("preview.png", b"\x89PNG\r\n\x1a\ncover")
        original, _ = roles.build(self.source, self.root / "old.wpk")
        base = strip_control(original, self.root / "workshop.wpk")
        custom = self.root / "custom.json"
        areas = [{"id": "head", "name": "点头部打开菜单", "box": [-0.2, -0.5, 0.2, 0], "menu": True},
                 {"id": "body", "name": "点上身复位", "box": [-0.4, 0, 0.4, 0.6], "type": "reset"}]
        touch = {"001__常服.model3.json": {"areas": areas}}
        custom.write_bytes(roles.json_bytes({"touch": touch}))
        output = self.root / "custom.wpk"
        self.assertEqual(convert_package(base, output, controls=custom)["touch"], touch)
        areas[0]["type"] = "reset"
        custom.write_bytes(roles.json_bytes({"touch": touch}))
        invalid = self.root / "invalid-controls.wpk"
        with self.assertRaisesRegex(ValueError, "工坊触控动作或菜单映射无效"):
            convert_package(base, invalid, controls=custom)
        self.assertFalse(invalid.exists())

    def test_current_protocol_zip_roundtrips_to_workshop_wpk(self):
        self.write("preview.png", b"\x89PNG\r\n\x1a\ncover")
        old, _ = roles.build(self.source, self.root / "old.wpk")
        base = strip_control(old, self.root / "workshop.wpk")
        bundle = self.root / "role.zip"
        catalog = convert_package(base, bundle)
        self.assertEqual(inspect_source(bundle)["version"], 4)
        self.assertEqual(roles.verify(bundle), catalog)
        legacy = self.root / "legacy-v4.zip"
        with zipfile.ZipFile(bundle) as modern, zipfile.ZipFile(legacy, "w") as previous:
            self.assertTrue(any(entry.endswith("/LovePetConfig/catalog.json") for entry in modern.namelist()))
            for entry in modern.namelist():
                data = modern.read(entry)
                if entry.endswith("LovePetConfig/manifest.json"):
                    manifest = json.loads(data)
                    digest = manifest["files_sha256"].pop("LovePetConfig/catalog.json")
                    manifest["files_sha256"]["LovePetControl/catalog.json"] = digest
                    data = roles.json_bytes(manifest)
                previous.writestr(entry.replace("LovePetConfig/", "LovePetControl/"), data)
        self.assertEqual(roles.verify(legacy), catalog)
        repacked = self.root / "recopy.wpk"
        self.assertEqual(convert_package(bundle, repacked), catalog)
        stripped = strip_control(bundle, self.root / "native.wpk")
        with zipfile.ZipFile(stripped) as restored, zipfile.ZipFile(base) as original:
            self.assertEqual(restored.namelist(), original.namelist())
            for name in original.namelist():
                self.assertEqual(restored.read(name), original.read(name))

    def test_android_share_reads_and_copies_without_losing_configuration(self):
        voice = "LovePetConfig/voices/recording.wav"
        wallpaper = "LovePetConfig/wallpaper-media/qa-wallpaper.png"
        members = {
            "LovePetConfig/manifest.json": roles.json_bytes({"format": "lovepet-portable", "version": 1}),
            "LovePetConfig/session.json": roles.json_bytes({"catalog": {"name": "角色", "costumes": [
                {"file": "plain/role.model3.json", "cubism3": True}], "voices": [{"file": voice, "caption": "字幕"}]}}),
            "LovePetConfig/performances.json": roles.json_bytes({"groups": {"costume": [{"tracks": {"voice": "recording"}}]}}),
            "LovePetConfig/wallpapers.json": roles.json_bytes([{"snapshot": {"scene": [{"media": "qa-wallpaper"}]}}]),
            "model/plain/role.model3.json": roles.json_bytes({"FileReferences": {"Moc": "role.moc3", "Textures": ["role.png"]}}),
            "model/plain/role.moc3": b"fixture", "model/plain/role.png": b"fixture", voice: b"voice", wallpaper: b"wallpaper",
            roles.VIEWER_META: roles.json_bytes({"type": "STD2_0", "encrypt": "false", "version": "1.0", "id": "1", "list": [
                {"costume": [{"name": "角色", "path": "lp-viewer-0.model3.json"}]}]}),
            "lp-viewer-0.model3.json": roles.json_bytes({"Version": 3, "FileReferences": {
                "Moc": "model/plain/role.moc3", "Textures": ["model/plain/role.png"]}}),
        }
        source = self.root / "share.zip"
        roles.write_archive(source, members)
        detail = inspect_source(source)
        self.assertEqual(detail, {"format": "lovepet-portable", "version": 1, "name": "角色", "costumes": 1,
                                  "uploadedVoices": 1, "performances": 1, "wallpapers": 1})
        self.assertEqual(roles.verify(source), detail)
        lpk = self.root / "copy.lpk"
        self.assertEqual(convert_package(source, lpk), detail)
        self.assertEqual(inspect_source(lpk), detail)
        self.assertEqual(roles.verify(lpk), detail)
        copied = self.root / "copy.zip"
        self.assertEqual(convert_package(lpk, copied), detail)
        self.assertEqual(lpk.read_bytes(), source.read_bytes())
        self.assertEqual(copied.read_bytes(), source.read_bytes())
        old = self.root / "old-share.zip"
        roles.write_archive(old, {path: value for path, value in members.items()
                                  if path not in {roles.VIEWER_META, "lp-viewer-0.model3.json"}})
        self.assertEqual(roles.verify(old), detail)
        with self.assertRaisesRegex(ValueError, "重新导出标准 LPK"):
            convert_package(old, self.root / "old-sharing.lpk")
        with self.assertRaisesRegex(ValueError, "完整保存为 ZIP"):
            convert_package(source, self.root / "copy.wpk")
        with self.assertRaisesRegex(ValueError, "分享包请完整保留"):
            strip_control(lpk, self.root / "base.wpk")
        del members[wallpaper]
        invalid = self.root / "missing-media.zip"
        roles.write_archive(invalid, members)
        with self.assertRaisesRegex(ValueError, "缺少壁纸素材"):
            roles.verify(invalid)

    def test_portable_spine_accepts_binary_skeleton_and_checks_atlas_references(self):
        model = {"type": 9, "skeleton": "role.skel", "atlases": [
            {"atlas": "role.atlas", "tex_names": ["page.png"], "textures": ["page.png"]},
        ]}
        native = {"type": 9, "skeleton": "model/plain/role.skel", "atlases": [
            {"atlas": "model/plain/role.atlas", "tex_names": ["page.png"], "textures": ["model/plain/page.png"]},
        ]}
        members = {
            "LovePetConfig/manifest.json": roles.json_bytes({"format": "lovepet-portable", "version": 1}),
            "LovePetConfig/session.json": roles.json_bytes({"viewerPackage": True, "catalog": {
                "name": "Spine", "costumes": [{"file": "plain/preview.json", "cubism3": False, "spine": True}],
            }}),
            "model/plain/preview.json": roles.json_bytes(model),
            "model/plain/viewer.json": b"{}",
            "model/plain/role.skel": b"skeleton",
            "model/plain/role.atlas": b"page.png\n",
            "model/plain/page.png": b"texture",
            "lp-viewer-0.model.json": roles.json_bytes(native),
            roles.VIEWER_META: roles.json_bytes({"type": "STD2_0", "encrypt": "false", "list": [
                {"costume": [{"path": "lp-viewer-0.model.json"}]},
            ]}),
        }
        bundle = self.root / "spine-share.lpk"
        roles.write_archive(bundle, members)
        self.assertEqual(roles.verify(bundle)["costumes"], 1)
        del members["model/plain/role.atlas"]
        roles.write_archive(bundle, members)
        with self.assertRaisesRegex(ValueError, "缺少模型素材"):
            roles.verify(bundle)

    def test_control_reuses_asset_already_referenced_by_base(self):
        action = "assets/motions/001/001__挥手__body-left.motion3.json"
        self.write("001__常服.model3.json", roles.json_bytes({"Version": 3, "FileReferences": {
            "Moc": "assets/model.moc3", "Textures": ["assets/model.png"],
            "Motions": {"Idle": [{"File": action}]},
        }}))
        output, catalog = roles.build(self.source, self.root / "shared.lpk")
        self.assertEqual(catalog["costumes"][0]["actions"][0]["file"], action)
        with zipfile.ZipFile(output) as archive:
            self.assertIn(action, archive.namelist())
            self.assertNotIn(roles.CONTROL_DIR + action, archive.namelist())

    def test_lowercase_cubism_idle_and_declared_mouth_survive_role_pack(self):
        action = "assets/motions/001/001__挥手__body-left.motion3.json"
        model_file = "001__常服.model3.json"
        group = {"Target": "Parameter", "Name": "LipSync", "Ids": ["ParamMouthOpenY2"]}
        self.write(model_file, roles.json_bytes({"Version": 3, "FileReferences": {
            "Moc": "assets/model.moc3", "Textures": ["assets/model.png"],
            "Motions": {"idle": [{"File": action, "FadeInTime": 0, "FadeOut": 250}]},
        }, "Groups": [group], "Controllers": {"LipSync": {"Gain": 7, "Items": [{"Id": "ParamMouthOpenY"}]}}}))
        output, _ = roles.build(self.source, self.root / "declared-mouth.lpk")
        with zipfile.ZipFile(output) as archive:
            model = json.loads(archive.read(model_file))
            self.assertEqual(model["FileReferences"]["Motions"], {
                "Idle": [{"File": action, "FadeInTime": 0, "FadeOut": 250}],
            })
            self.assertEqual(model["Groups"], [group])
            self.assertEqual(model["Controllers"]["LipSync"]["Items"][0]["Id"], "ParamMouthOpenY2")
            self.assertEqual(model["Controllers"]["LipSync"]["Gain"], 7)
            self.assertIn(action, archive.namelist())

    def test_missing_reference_rejected(self):
        (self.source / "assets/model.moc3").unlink()
        with self.assertRaisesRegex(ValueError, "找不到资源"):
            roles.from_folder(self.source)

    def test_merge_identical_outfits_preserves_legacy_ids(self):
        first = {"id": 1, "name": "常服", "flag": "outfit_one", "file": "one.model3.json", "hitRegions": {},
                 "actions": [{"id": 0, "name": "挥手", "flag": "first_hand", "file": "assets/hand.motion3.json"}],
                 "expressions": []}
        second = {**first, "id": 2, "flag": "outfit_two", "file": "two.model3.json",
                  "actions": [{**first["actions"][0], "flag": "second_hand"}]}
        models = {first["file"]: {}, second["file"]: {}}
        merged, = merge_outfits([first, second], models, [])
        self.assertEqual(merged["id"], 1)
        self.assertEqual(merged["aliasIds"], [2])
        self.assertEqual(merged["aliasFlags"], ["outfit_two"])
        self.assertEqual(merged["actions"][0]["aliasFlags"], ["second_hand"])
        self.assertEqual(list(models), [first["file"]])

    def test_display_numbering_rejected(self):
        motion = self.source / "assets/motions/001/001__挥手__body-left.motion3.json"
        motion.rename(motion.with_name("001__挥手（2）__body-left.motion3.json"))
        with self.assertRaisesRegex(ValueError, "自动重名编号"):
            roles.from_folder(self.source)

    def test_tampered_asset_rejected(self):
        original, _ = roles.build(self.source, self.root / "valid.zip")
        broken = self.root / "broken.zip"
        with zipfile.ZipFile(original) as good, zipfile.ZipFile(broken, "w") as bad:
            for file in good.namelist():
                payload = good.read(file)
                bad.writestr(file, payload + b"changed" if file == "assets/model.png" else payload)
        with self.assertRaisesRegex(ValueError, "文件校验失败"):
            roles.verify(broken)


if __name__ == "__main__":
    unittest.main()
