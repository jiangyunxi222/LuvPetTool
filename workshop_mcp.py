"""Local MCP interface for the native Workshop exporter."""

import argparse
from contextlib import contextmanager
from hashlib import file_digest
import os
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from typing import Literal
from zipfile import BadZipFile

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from role_builder import JSON_LIMIT, read_json
from viewer_formats import create_workshop_project, inspect_source, workshop_cover_precedes_model


@contextmanager
def report_tool_errors():
    try:
        yield
    except (OSError, ValueError, TypeError, KeyError, BadZipFile) as error:
        raise ToolError(str(error)) from error


def sha256(file):
    with file.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def summarize(file):
    package = inspect_source(file)
    if package.get("format") != "STM_1_0":
        raise ValueError("文件不是 EX Studio 原生工坊 WPK")
    return {"path": str(file), "bytes": file.stat().st_size, "sha256": sha256(file),
            "title": package["name"], "format": package["format"]}


def create_server(workspace, export_dir):
    mcp = MCPServer("LuvPetTool Workshop")

    def source_file(name, suffix):
        file = (workspace / name).resolve(strict=True)
        if not file.is_relative_to(workspace) or not file.is_file() or file.suffix.lower() != suffix:
            raise ValueError(f"请选择工作区中的 {suffix} 文件")
        return file

    @mcp.tool()
    @report_tool_errors()
    def inspect_workshop_wpk(package: str) -> dict[str, str | int | bool]:
        """读取工作区的原生 WPK，返回标题、格式、字节数和 SHA-256。"""
        return summarize(source_file(package, ".wpk"))

    @mcp.tool()
    @report_tool_errors()
    def export_workshop_wpk(
        model: str,
        cover: str,
        output_name: str,
        title: str | None = None,
        author: str = "",
        description: str = "",
        recipe: str | None = None,
        reference: str | None = None,
        replace: bool = False,
        cover_source: Literal["camera", "file"] | None = None,
    ) -> dict[str, str | int | bool]:
        """离线导出 Cubism 原生工坊 WPK。

        省略 cover_source 并传入 reference 时，从原包识别封面与模型的顺序。
        cover_source="camera" 表示封面在前，"file" 表示模型在前。recipe 可指定完整的对照元数据。
        """
        source = source_file(model, ".json")
        preview = source_file(cover, ".png")
        filename = PureWindowsPath(output_name)
        reserved = os.path.isreserved(output_name) if hasattr(os.path, "isreserved") else filename.is_reserved()
        if (filename.name != output_name or filename.suffix.lower() != ".wpk" or reserved
                or any(ord(c) < 32 or c in ':<>|"*?' for c in output_name)):
            raise ValueError("输出名称应为单个 .wpk 文件名")
        output = export_dir / output_name
        if export_dir.resolve() != export_dir or output.is_symlink() or output.resolve().parent != export_dir:
            raise ValueError("输出文件需位于指定导出目录内")
        comparison = source_file(reference, ".wpk") if reference else None
        if comparison == output.resolve() or (comparison and output.exists() and output.samefile(comparison)):
            raise ValueError("对照原包需要独立于导出文件")
        arguments = None
        if recipe:
            if author or description or cover_source is not None:
                raise ValueError("对照导出的作者、介绍和封面顺序从对照文件读取")
            recipe_path = source_file(recipe, ".json")
            if recipe_path.stat().st_size > JSON_LIMIT:
                raise ValueError("对照文件超过大小限制")
            arguments = read_json(recipe_path)
        if output.exists() and not replace:
            raise FileExistsError(f"{output.name} 已存在。重新导出可以指定 replace。")
        preview_first = cover_source != "file"
        if comparison is not None and arguments is None and cover_source is None:
            preview_first = workshop_cover_precedes_model(comparison)
        export_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=export_dir) as directory:
            staged = Path(directory) / output_name
            create_workshop_project(
                source, staged, preview, title, exstudio_recipe=arguments, native_workshop=True,
                workshop_details={
                    "author": author, "description": description, "preview_first": preview_first,
                } if arguments is None else None,
            )
            result = summarize(staged)
            if comparison:
                result["referenceSha256"] = sha256(comparison)
                result["byteExact"] = result["sha256"] == result["referenceSha256"]
            if replace:
                staged.replace(output)
            elif os.name == "nt":
                staged.rename(output)
            else:
                os.link(staged, output)
        result["path"] = str(output)
        return result

    return mcp


def main(argv=None):
    parser = argparse.ArgumentParser(description="LuvPetTool MCP (stdio)")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("LuvPetTool-Exports"))
    options = parser.parse_args(argv)
    workspace = options.workspace.resolve()
    export_dir = (workspace / options.output_dir).resolve()
    if not workspace.is_dir():
        parser.error("工作区目录不存在")
    if not export_dir.is_relative_to(workspace) or (export_dir.exists() and not export_dir.is_dir()):
        parser.error("导出目录需位于工作区内")
    create_server(workspace, export_dir).run("stdio")
