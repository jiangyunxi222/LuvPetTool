# LuvPet 制作工具

LuvPetTool 是 Windows 离线角色包制作工具。先制作 ViewerEX 工坊底包，再从成品 WPK 导出带 LuvPet 作者扩展的副本。安卓从「模型记录」导出和恢复用户的演出、上传语音与字幕及已保存壁纸。[角色包协议](PROTOCOL.md) · [WPK 与 LPK 最小版式](PROTOCOL.md#角色包最小版式) · [配置模块路径](PROTOCOL.md#按内容选择写入位置) · [共享素材示例](PROTOCOL.md#跨模块引用示例) · [开发验收](PROTOCOL.md#开发验收)

[下载 LuvPet 制作工具](https://github.com/jiangyunxi222/LuvPetTool/releases/latest)

## Electron 工作台

- 打开模型 JSON、WPK、LPK 或素材文件夹。原生工坊编辑器按模型列出动作事件和触控区域，可设置 `Tick` 等动作组、淡入淡出、时长、倍速和透明触控。使用「导出 LPK」可得到独立的 ViewerEX 模型包，使用「导出工坊 WPK」可制作带封面的工坊包。
- Spine 工坊配置可从 JSON 或现有包打开。工作台显示动画名称与骨骼触控框，可编辑插槽初始颜色、色板和不透明度。成包时收集骨骼、图集、配套贴图和语音。LPK 无需封面，WPK 沿用工坊封面流程。[Spine 插槽配置](PROTOCOL.md#原生-spine-工坊配置)
- 「Cubism 控制器」可编辑参数值、部件透明度、网格透明度和网格颜色。参数支持添加及排序预设，透明度以百分比录入，设置随工坊 WPK 或独立 LPK 导出。[Cubism 控制器字段](PROTOCOL.md#cubism-固定值控制器)
- Cubism 的「动作事件」可添加和移除浮点变量条件与操作，导出时按 Cubism 模型版本写入原生字段。[Cubism 浮点变量](PROTOCOL.md#cubism-浮点变量)
- 「Cubism 控制器」可编辑六种参数循环的范围、时长、间隔、混合和时间同步，导出时写入原生 WPK 或 LPK。[Cubism 参数循环](PROTOCOL.md#cubism-参数循环)
- 「触控拖动」可将网格触控区绑定到参数，配置拖动方向、参数范围、松手恢复及边界事件。[Cubism 触控拖动](PROTOCOL.md#cubism-触控拖动)
- 「参数触发」可为同一模型参数设定多个阈值，按穿越方向触发原生动作。[Cubism 参数触发](PROTOCOL.md#cubism-参数触发)
- 「区域触发」可为多个触发区域设定进入或离开目标区域时的原生动作。[Cubism 区域触发](PROTOCOL.md#cubism-区域触发)
- `LuvPetConfig` 面板从已成包的 WPK 生成作者扩展，可载入触控配置和图层项目。原生成员逐字节保留，已有的 Android 用户配置随包保留。演出组、自定义语音和已保存壁纸由 Android 写入。原生编辑草稿先导出成底包，再打开该底包添加配置。[文件归属与版本](PROTOCOL.md#文件归属与版本) · [共享素材目录](PROTOCOL.md#共享素材归属)
- Windows 工作台由 Electron 承载，界面使用 HTML、CSS 和 JavaScript，打包与校验走离线 Python 工作者。运行源码可用 Electron 的 `electron .`。旧版的图层及素材可视化编辑器仍可用 `python role_builder.py` 启动。

构建 Electron 目录版时，给 `build-windows.ps1` 传入 `-ElectronDirectory`，指向解包后的 Windows Electron 目录。构建成功后从输出目录运行 `LuvPetTool.exe`。

## 读取、制作与转换

- 「源模型」读取 Cubism 模型 JSON 和引用的贴图、动作、音频及子模型。选择封面，再点「制作工坊底包」输出原生 WPK。也可以从约定格式的素材文件夹或 ViewerEX LPK 制作，或直接打开 EX Studio 导出的 WPK。
- 「角色包」读取 ViewerEX 的 WPK 和 LPK，以及安卓 LuvPet 导出的带配置角色包。
- 「图层与贴纸」提供封面定位预览。可以添加或替换图片、拖动位置、调整宽度和角度、设定初始可见性，并将图层放在角色前方或后方，再排序。点击「使用图层」，接着点「制作配置包」将编辑结果写进 WPK。之后可以重新打开成包继续编辑。
- 「素材工作台」列出包内素材，可按路径筛选、预览图片和文本、提取原始素材。选择「工坊底包」替换素材后，用「制作工坊底包」生成原生 WPK。选择「LuvPet 扩展」时，用「制作配置包」把替换映射写入 `LovePetConfig/`。
- 选择原生创意工坊 WPK，制作带 `LovePetConfig/` 的版本。封面、原生触控和内嵌 LPK 都会保留。使用「导出通用底包」可恢复原生 WPK。
- 「工坊触控」可选填自定义 JSON，设置 LuvPet 的角色触控、菜单和播放操作。
- 标准 ViewerEX LPK 可另存为 LPK。新作品先制作并验证工坊底包，再添加 LuvPet 专有功能。
- 成包后可在 Windows 或安卓 LuvPet 的模型记录中导入。

Windows 工作台以 ZIP 发布，解压后运行目录里的 `LuvPetTool.exe`。运行源码需 Python 3.11 或更新版本，依赖见 `requirements.txt`。

```powershell
python -m pip install -r requirements.txt
python role_builder.py
python role_builder.py workshop-base C:\Roles\Model.lpk C:\Roles\Workshop.wpk --preview C:\Roles\Preview.png
python role_builder.py project-base C:\Roles\Model.model3.json C:\Roles\Workshop.wpk --preview C:\Roles\Preview.png
python role_builder.py convert C:\Roles\Workshop.wpk C:\Exports\Example.wpk
python role_builder.py convert C:\Roles\Workshop.wpk C:\Exports\Layered.wpk --layers C:\Roles\LayerProject
python role_builder.py convert C:\Exports\Example.wpk C:\Exports\Controlled.wpk --controls C:\Roles\Control.json
python role_builder.py verify C:\Exports\Controlled.wpk
python role_builder.py strip-control C:\Exports\Example.wpk C:\Exports\Example-base.wpk
```

## 从 Cubism 工程导出原生 WPK

`--native-wpk` 使用 Cubism 工程和 PNG 封面生成原生工坊包。标题默认取工程名称。作者和介绍可在命令行指定。需要指定外层文件顺序时，`--cover-source camera` 写封面在前，`--cover-source file` 写模型在前。复现已有 EX Studio 包时，以对照包记录的顺序为准。

```powershell
python role_builder.py project-base C:\Roles\Model.model3.json C:\Roles\Workshop.wpk --preview C:\Roles\Preview.png --native-wpk --author 作者 --description-file C:\Roles\Intro.txt
```

## 本地 MCP

Electron 工作台的「复制 MCP 配置」会让你选择工作区，再将客户端配置复制到剪贴板。客户端按需启动同一套制作后端，可在工作台关闭时运行。连接使用本地标准输入输出。模型、封面、对照原包和导出都位于指定工作区，默认写入 `LuvPetTool-Exports`。

- `export_workshop_wpk` 从 Cubism JSON 和 PNG 封面导出工坊 WPK，支持指定标题、作者和介绍。传入 `reference` 后，默认从原包识别封面和模型的归档顺序。需要手动指定时，`cover_source="camera"` 表示封面在前，`"file"` 表示模型在前。传入 EX Studio 的对照文件 `recipe` 和原 WPK `reference`，可获取双方 SHA-256 和逐字节比较结果。默认保留已有同名文件。
- `inspect_workshop_wpk` 读取原生工坊 WPK 的标题、格式、字节数和 SHA-256。

手动配置时，Electron 版使用 `resources\backend\LuvPetToolWorker.exe`，传统窗口版使用与主程序同目录的 `LuvPetToolWorker.exe`。两者的参数都是 `--mcp --workspace C:\Roles`。源码可用 `python workshop_editor.py --mcp --workspace C:\Roles`。如需更改导出子目录，使用 `--output-dir`。

## EX Studio 对照导出

对照模式使用同一份 Cubism 工程重建 EX Studio 的原生 WPK 或 LPK。工程可通过原生动作加载衣装、触控和菜单子模型。它使用源工程的贴图、动作、语音和模型 JSON。对照文件只记录导出标识、标题、Windows 工程路径和成员时间。比较 WPK 时另用同一张 PNG 封面。

```powershell
python role_builder.py project-base C:\Roles\Model.model3.json C:\Roles\Tool.wpk --preview C:\Roles\Preview.png --exstudio-recipe C:\Roles\WorkshopExport.json
python role_builder.py project-base C:\Roles\Model.model3.json C:\Roles\Tool.lpk --exstudio-recipe C:\Roles\LpkExport.json
Get-FileHash C:\Roles\Tool.wpk,C:\Roles\Studio.wpk -Algorithm SHA256
```

两种对照文件都含 `modelId`、`title`、`originalProjectDirectory`、`exportTime`、`textureTimes` 和可选的 `sourceTimes`。WPK 还需要 `itemId`、`key`、`previewFile`、`previewTime`，可选 `author` 和 `description`。WPK 对照可用 `previewFirst` 指定封面与内嵌 LPK 的顺序，用 `innerExportTime` 记录内嵌 LPK 的生成时间，用 `configTime` 记录外层 `config.json` 的独立时间。LPK 需要 `character` 和 `costume`，可选 `version`。时间写成不带时区的本地 ISO 时间，`textureTimes` 顺序与模型 JSON 的贴图列表一致，`sourceTimes` 用工程相对路径作为键。若缺少普通资源的时间，工具使用源文件的修改时间。`archiveTimes` 可按内嵌 LPK 的成员名记录各自的时间，覆盖同一源文件在 Cubism 2 和 Cubism 3 子模型中的不同时间。

Windows 下运行 `pwsh -File build-windows.ps1` 可打包 EXE，需要环境中已有 PyInstaller，并安装 `requirements.txt` 中的依赖。离线环境可用 `-PyInstallerModules`、`-ImageModules` 和 `-McpModules` 指定本地模块目录。协议回归测试运行 `python -m unittest discover -s tests -v`。
