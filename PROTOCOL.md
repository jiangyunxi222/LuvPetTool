# LuvPet 角色包协议

本协议供 LuvPetTool、LuvPet Android 和 LuvPet Windows 共同使用。角色包采用 **WPK 或 LPK**。每份包都必须有可独立加载的 **Live2DViewerEX 原生底包**，可按需携带 **LuvPet 配置**。界面名称为「LuvPetConfig」，归档成员路径固定使用大小写完全一致的 **`LovePetConfig/`**。

[最小版式](#角色包最小版式) · [模块与素材路径](#按内容选择写入位置) · [路径与标识解析](#字段的路径基准) · [完整配置示例](#跨模块引用示例) · [导入回退与验收](#导出与异常处理)

## 协议边界

1. **工坊底包**由 EX Studio 或 LuvPetTool 制作。模型、动作、表情、原声、原生触控和模型菜单均由原生入口解析。Cubism 与 Spine 运行库由应用提供。
2. **作者扩展**由 LuvPetTool 写入，用于 LuvPet 专属触控、衣装显示名、图层贴纸和素材覆盖。作者扩展使用 WPK，Windows 与 Android 均可加载。
3. **用户配置**由 Android 写入和恢复，用于演出组、自定义语音与字幕、已保存壁纸、收藏和当前衣装。支持 WPK 和独立 LPK。Windows 可以随源包转存这些数据。系统权限、当前壁纸应用状态和设备本地编号由系统或应用管理。

WPK 的 `LovePetConfig/` 与工坊 `config.json` 同级。独立 LPK 的 `LovePetConfig/` 在归档根目录。两种包删除整个附加目录后，仍须能从 ViewerEX 原生入口打开。原生入口仅引用底包素材。添加或更新附加配置时，WPK 的封面、工坊索引和内嵌 LPK 按原字节保留。

## 文件归属与版本

| 内容 | 写入方 | 版本入口 |
| --- | --- | --- |
| ViewerEX 原生底包 | EX Studio、LuvPetTool | WPK 的原生 `config.json` 与内嵌 LPK，或独立 LPK 的原生索引 |
| [WPK 作者扩展](#wpk-作者扩展-v4)，含自定义触控、衣装名、贴纸和素材覆盖 | LuvPetTool | `LovePetConfig/manifest.json`，`format` 为 `bandorilovepet-role`，`version` 为 `4` |
| [WPK 用户配置](#wpk-用户配置的索引)，含演出、上传语音与字幕、壁纸、收藏和衣装选择 | LuvPet Android | `LovePetConfig/profile/profile.json`，`format` 为 `luvpet-workshop-profile`，`version` 为 `1` |
| [LPK 用户配置](#lpk-分享配置的索引)，保存同类用户数据及其角色索引 | LuvPet Android | `LovePetConfig/manifest.json`，`format` 为 `lovepet-portable`，`version` 为 `1` |

读写时先识别容器，再按入口路径和 `(format, version)` 识别配置。WPK 作者清单和独立 LPK 分享清单都使用文件名 `manifest.json`，各自使用上表对应的格式标识和字段。`version` 写为 JSON 整数，属于对应的数据格式。

## 角色包最小版式

下表使用从归档根开始的成员路径。用 `123/` 代表 WPK 的实际物品编号目录。每行列出必须附加到有效底包的成员。配置引用素材时，一并写入对应的素材文件。

| 输出目标 | 必须附加的成员 | 对应入口 |
| --- | --- | --- |
| 原生 WPK 或 LPK | 无 | ViewerEX 原生入口 |
| WPK 带作者扩展 | `123/LovePetConfig/manifest.json` 和 `123/LovePetConfig/catalog.json` | `bandorilovepet-role` v4 |
| WPK 带用户配置 | `123/LovePetConfig/profile/profile.json` | `luvpet-workshop-profile` v1，`voices`、`wallpapers` 必填，允许为空数组 |
| WPK 同时携带两类配置 | 上述两组 WPK 成员 | 分别使用各自的入口和版本 |
| LPK 带用户配置 | `LovePetConfig/manifest.json` 和 `LovePetConfig/session.json` | `lovepet-portable` v1，随标准 ViewerEX LPK 一起交付 |

### 读取与提交顺序

1. **定位原生入口。** WPK 从工坊 `config.json` 定位内嵌 LPK，独立 LPK 从 `config.mlve` 索引定位模型入口。取工坊索引所在目录或独立 LPK 根目录作为查找附加配置的起点。
2. **识别附加模块。** WPK 单独检查作者清单和 `profile/profile.json`。独立 LPK 检查分享清单和 `session.json`。每个已出现的模块必须提供对应入口。按上一节定义的 `format` 和 `version` 选择读取规则。
3. **校验并应用。** Android 在暂存目录内加载附加配置、检查文件引用并导入模型，成功后提交。Windows 校验并应用 WPK 作者扩展，Android 用户配置作为随包转存数据。ViewerEX 直接走原生入口。
4. **回退到原生入口。** 可选模块验证失败时，按[平台回退规则](#导出与异常处理)重新走原生载入。原生索引、模型入口或必需素材缺失时报告导入失败。

### 按内容选择写入位置

下表路径相对该包的 `LovePetConfig/`。表中 `→` 表示 JSON 字段。v1 用户配置部分模块共用索引，按字段区分。素材按所属类型存放，同一素材在角色包内存一份，多个模块通过标识或路径引用。

| 功能与写入方 | WPK 配置位置 | LPK 配置位置 | 素材目录或引用方式 |
| --- | --- | --- | --- |
| 作者触控、菜单区域与衣装名称 · Tool | `catalog.json` → `touch`、`menuAreas`、`costumeNames` | — | 引用底包模型路径、网格 ID 或原生动作组 |
| 作者图层与贴纸 · Tool | `catalog.json` → `layers` | — | 图片放 `assets/layers/`，图层按 `asset` 引用 |
| 作者素材覆盖 · Tool | `catalog.json` → `overrides` | — | 替换文件放 `assets/overrides/`，以被替换的原生路径为键 |
| 演出模式 · Android | `profile/performances.json` | `performances.json` | 按衣装 `flag` 分组，轨道引用同类型的条目 `flag` |
| 上传语音与字幕 · Android | `profile/profile.json` → `voices` | `session.json` → `catalog.voices` | 字幕写 `caption`。音频放 WPK 的 `profile/voices/` 或 LPK 的 `voices/` |
| 已保存壁纸 · Android | `profile/profile.json` → `wallpapers` | `wallpapers.json` | 图片和视频放 WPK 的 `profile/wallpaper-media/` 或 LPK 的 `wallpaper-media/`，场景通过 `media` 引用 |
| 角色个人设置 · Android | `profile/profile.json` → `personal` | `session.json` → `personal` | 收藏保存条目标识，当前衣装保存整数 ID |

例如，两个演出组和一份壁纸可以共用一条音频。三个引用均填写同一个语音 `flag`，音频与字幕通过语音索引查找。保存壁纸时，场景、开关及随壁纸保存的演出配置封存到该壁纸快照。此后，编辑 `performances.json` 更新的是模型记录的演出。

LuvPetTool 更新 WPK 作者扩展时逐个复制 `profile/` 的成员。Android 导出带配置 WPK 时，用当前用户数据重建 `profile/` 并保留有效的作者扩展。Android 导入壁纸媒体时为接收设备分配新编号，并同步更新各快照引用。

### 制作和交换

1. 用 EX Studio 或 LuvPetTool 制作原生 WPK，在 ViewerEX 验证角色与互动后发布到工坊。只需要离线交换普通模型时，可制作独立 LPK。
2. 需要作者扩展时，在 LuvPetTool 中打开已成包的 WPK，使用「LuvPetConfig」生成配置副本。扩展与工坊索引同级，原生封面、索引及内嵌 LPK 的内容逐字节保留。
3. 需要分享演出、上传语音和壁纸时，从 Android 的「模型记录」选择「带 LuvPet 配置」导出。在另一台 Android 设备导入整包即可恢复。选择「通用底包」导出独立的 ViewerEX 模型。

[归档目录](#wpk-归档布局) · [素材引用](#共享素材归属) · [错误回退和验收](#导出与异常处理)

## 格式与平台支持

| 格式 | LuvPetTool | LuvPet Windows | LuvPet Android |
| --- | --- | --- | --- |
| 原生 WPK | 读取、编辑、生成工坊包 | 导入并按 WPK 导出 | 导入并按 WPK 导出 |
| WPK 加作者扩展 v4 | 从已完成的 WPK 生成配置副本，也可导出通用底包 | 读取作者扩展。导出可保留源包配置或剥离整个配置目录 | 读取作者扩展。带配置导出保留有效的作者扩展 |
| WPK 加 Android 用户配置 v1 | 重新生成作者扩展时透传已有的用户配置 | 读取原生模型及有效的作者扩展。用户配置可随原包导出 | 导入并恢复用户配置，可从本机重写并导出 |
| 原生 LPK | 读取、生成独立的 `STD2_0` LPK | 导入并按 LPK 导出 | 导入。工坊加密 LPK 需要原配套的 `config.json` |
| LPK 加 Android 分享配置 v1 | 检查标准 LPK 的分享清单和引用 | 读取原生模型。可从源包保留或剥离配置 | 导入并恢复用户配置。非 WPK 模型记录导出为标准 LPK |
| 模型 JSON 与配套素材 | 作为制作来源，可生成 WPK 或 LPK | 导入模型。角色包导出入口面向 WPK、LPK | 通过目录授权导入，之后可从模型记录导出 LPK |

ZIP 用于制作工具的素材整理和历史转换。角色包的导入和导出使用 WPK、LPK，模型 JSON 可连同配套素材直接导入。

## WPK 归档布局

面向 ViewerEX 交付的 WPK 使用物品编号目录，例如 `123/config.json`，让 ViewerEX 解包后能在工坊库中列出模型。LuvPet 和工具也可读取工坊索引在根目录的包。重新导出这类包时，工具和 LuvPet 优先取原生 `fileId`，其次取内嵌 LPK 的文件名主干。有 1 至 20 位纯数字物品编号时自动补目录。制作方交付前应检查导出结果里实际存在该目录。

`LovePetConfig/` 放在 **WPK 归档内工坊 `config.json` 的同级目录**。例如索引位于 `123/config.json` 时，以 `123/` 为起点解析 `lpkFile` 和 `previewFile`。作者清单位于 `123/LovePetConfig/manifest.json`，用户清单位于 `123/LovePetConfig/profile/profile.json`。内嵌 LPK 自己是一份归档，存放原生模型及其素材。若原 WPK 的索引在归档根目录，同级规则照用。

```text
<工坊目录>/
  config.json                         ViewerEX 工坊索引
  <物品编号>.lpk                       ViewerEX 原生模型、贴图、动作、表情、语音
  <封面>.png 或 <封面>.jpg              ViewerEX 工坊封面，部分工坊原包省略
  LovePetConfig/
    manifest.json                     作者扩展 v4 的版本与哈希
    catalog.json                      作者配置，含触控、衣装名称、图层和素材覆盖
    assets/
      layers/                         图层和贴纸图片，供多个图层引用
      overrides/                      作者提供的替换素材，按原生资源路径引用
    profile/                          Android 用户配置，可单独存在
      profile.json                    Android 用户配置 v1 的版本、语音索引、壁纸和个人设置
      performances.json               演出组和演出开关
      voices/                         用户上传的音频，演出组和壁纸按同一语音标识引用
      wallpaper-media/                壁纸图片和视频，多个壁纸快照可共用
```

所有 JSON 使用 UTF-8。归档路径使用 `/`，每个引用的大小写须和对应成员一致。禁止绝对路径、父目录引用和同名条目，大小写不同的同名条目也视为重复。作者扩展仅写入协议允许的 `catalog.json` 字段、清单和实际引用的素材。Android 用户配置成员采用[模块路径表](#按内容选择写入位置)所列位置。说明文档、脚本和未引用的作者素材放在制包项目目录。

### 字段的路径基准

| 引用位置 | 解析基准 | 示例 |
| --- | --- | --- |
| WPK 工坊 `config.json` 的 `lpkFile`、`previewFile` | WPK 内 `config.json` 所在目录 | `123.lpk` → `123/123.lpk` |
| WPK 作者清单的 `files_sha256` 键 | WPK 内 `config.json` 所在目录 | `LovePetConfig/catalog.json` → `123/LovePetConfig/catalog.json` |
| `touch`、`costumeNames` 的模型键与 `overrides` 的资源键 | 内嵌 LPK 的原生路径 | `models/role.model3.json`。保持内嵌 LPK 里的相对路径和大小写 |
| `layers[].asset` 与 `overrides` 的替换值 | WPK 内 `LovePetConfig/` | `assets/layers/badge.webp` → `123/LovePetConfig/assets/layers/badge.webp` |
| 用户语音 `file` | 固定使用 `LovePetConfig/voices/` 逻辑前缀。WPK 封装时只在归档成员路径增加 `profile/` | `LovePetConfig/voices/greeting.wav` → WPK 的 `123/LovePetConfig/profile/voices/greeting.wav`，或 LPK 的 `LovePetConfig/voices/greeting.wav` |
| LPK `session.json` 的衣装 `file` 与原声音频 `file` | LPK 的 `model/` | `plain/outfit.model3.json` → `model/plain/outfit.model3.json` |
| 壁纸 `snapshot.scene[].media` | 当前包壁纸媒体目录内的唯一文件名主干 | `stage-room` → `wallpaper-media/stage-room.webp`，WPK 的媒体目录在 `profile/` 内 |
| 演出 `groups` 的键 | 当前角色的衣装 `flag` | `viewer-costume-1` |
| 演出 `tracks.action`、`tracks.expression`、`tracks.voice` | 当前角色、当前类型的内容索引 | `user-voice-…` 先匹配语音条目的 `flag`，再读其 `file` |

### 共享素材归属

| 素材类型 | WPK 成员，省略工坊目录 | LPK 成员 | 查找依据 |
| --- | --- | --- | --- |
| 原生模型、贴图、动作、表情、原声 | 内嵌 LPK 的原生成员 | 原生成员。Android 重建的 LPK 使用 `model/` | 原生路径或条目 `flag` |
| 作者图层图片和贴纸 | `LovePetConfig/assets/layers/` | 由 WPK 作者扩展提供 | `layers[].asset` 路径 |
| 作者替换素材 | `LovePetConfig/assets/overrides/` | 由 WPK 作者扩展提供 | `overrides` 以原生路径定位资源，以配置相对路径定位替换文件 |
| 用户上传音频 | `LovePetConfig/profile/voices/` | `LovePetConfig/voices/` | 语音 `flag` 与记录的 `file`，字幕保存在 `caption` |
| 壁纸图片和视频 | `LovePetConfig/profile/wallpaper-media/` | `LovePetConfig/wallpaper-media/` | `snapshot.scene[].media`，对应文件名主干 |

共享范围为同一角色包。每个标识在其类型内定位到唯一资源，同一资源在对应目录存一份，可由多个模块引用。显示名用于界面展示，更新显示名时保留现有标识。

- **语音**。演出与壁纸填写同一个语音 `flag`。语音索引保存文件路径、显示名和字幕，`performances.json` 和壁纸快照只记录语音标识。
- **壁纸图片与视频**。两份壁纸可以填写相同的 `scene[].media`，各自保存摆位。媒体文件名主干即编号，同一个编号只允许一个文件，例如 `stage-room.webp` 与 `stage-room.png` 不能共用 `stage-room`。
- **作者贴纸**。多个图层可以填写相同的 `layers[].asset`，各自保存位置、旋转及透明度。
- **原生素材**。动作、表情和原声通过模型条目引用。需要覆盖时，把替换素材按作者扩展规则写入 `assets/overrides/`，底包中的原件继续供 ViewerEX 使用。

[完整示例](#跨模块引用示例) · [替换项规则](#素材替换与导出)

## WPK 作者扩展 v4

在 LuvPetTool 的「工坊底包」编辑 ViewerEX 原生配置。用源素材或独立 LPK 生成新 WPK 时提供 PNG 或 JPG 封面。完成底包后，用「LuvPetConfig」从该 WPK 导出配置副本。工具原样保留封面、原生索引、内嵌 LPK 和其他工坊成员的内容与相对布局。源包的工坊文件散放在根目录时，导出会按上文补上物品编号目录。已有的封面、LPK、`config.json` 依次以无压缩方式写入，再写入附加目录。

- `manifest.json` 必填 `format`、`version`、`lpk_sha256`、`config_sha256`、`files_sha256`。`format` 固定为 `bandorilovepet-role`，`version` 为整数 `4`。两个单文件哈希分别取内嵌 LPK 和原生索引的原始字节。`files_sha256` 的键相对 `config.json` 所在目录，例如 `LovePetConfig/catalog.json`，仅列出作者配置和实际引用的作者素材，每个文件只列一次。清单自身及 `profile/` 下的用户数据均排除在作者素材哈希之外。每个哈希编码为 64 个小写十六进制字符。编辑或替换底包后应重新生成清单。
- `catalog.json` 必填 `name`、`game`、`group`，取 1 至 200 字符的非空字符串。可选字段为 `touch`、`costumeNames`、`menuAreas`、`layers`、`overrides`。`costumeNames` 是内嵌 LPK 模型路径到衣装显示名的对象。`menuAreas` 是区域名称数组，最多 128 项。
- 新作品使用 `LovePetConfig/`。兼容导入的 v4 `LovePetControl/` 使用相应旧路径，图层与素材覆盖使用当前目录。同一份 WPK 只保留一套作者清单。

[ViewerEX 创意工坊导出](https://live2d.pavostudio.com/doc/en-us/exstudio/workshop-uploader/) · [ViewerEX 触控配置](https://live2d.pavostudio.com/doc/en-us/live2d/model-config/#hitareas)

下面是一份带衣装显示名的最小 `catalog.json` 示例。把示例键替换为内嵌 LPK 中实际存在的模型路径。直接写入包时，省略 `touch` 会沿用底包原生触控。使用命令行 `convert 底包.wpk 配置版.wpk --controls 作者配置.json` 首次添加扩展时，工具会按底包触控生成初始映射，并生成绑定当前底包的哈希清单。

```json
{
  "name": "示例角色",
  "game": "示例作品",
  "group": "示例分组",
  "costumeNames": {"001.model3.json": "初始衣装"}
}
```

### 自定义接管

普通工坊转换可从底包生成初始触控配置。只添加图层时，默认保留底包原生触控。可从成包内取出 `LovePetConfig/catalog.json` 编辑，在「工坊触控」选择该 JSON 后重新输出 WPK。命令行可用 `convert 原包.wpk 输出.wpk --controls 控制配置.json`。提供 `touch` 时，列出的模型使用自定义映射，其余模型沿用原生触控。使用空对象可关闭整包的角色点按。

`touch` 按底包内的 Cubism 模型配置路径索引。每条区域有 `id`、`name`，可选 `order`（数字越大越优先）和 `box`（模型坐标中的 `[xmin, ymin, xmax, ymax]`，Y 轴朝下）。省略 `box` 时，`id` 对应底包里的可触控网格。可见模型自定义区域优先于它的工坊触控子模型。

引用网格的触控区域可设置 `"ignoreVisibility": true`，允许网格透明时继续触发。这对应原生工坊配置的 `IgnoreVisibility` 或 `ignore_visibility`。转换原生触控到 LuvPet 配置时保留该标记。

每个区域选一种操作。写 `"menu": true` 打开 LuvPet 菜单。写 `"group": "动作组名称"` 从底包读取原动作组。写 `"type"` 和 `"item"` 按工作台编号播放 `action`、`expression`、`voice`，或切换 `costume`。`"type": "reset"` 恢复待机。`"type": "layer"` 的 `item` 填图层编号，点按会切换指定层的显示状态。模型级可选 `tap` 接收未命中具体区域的点按，数值为底包动作组名称。

```json
{
  "name": "示例角色",
  "game": "示例作品",
  "group": "示例分组",
  "touch": {
    "001.model3.json": {
      "areas": [
        {"id": "my-menu", "name": "点左肩开菜单", "box": [-0.4, -0.3, -0.1, 0.1], "menu": true},
        {"id": "my-action", "name": "点右肩播放动作", "box": [0.1, -0.3, 0.4, 0.1], "type": "action", "item": 0}
      ]
    }
  }
}
```

### LuvPet 图层与贴纸

在 Windows 工具的「图层与贴纸」编辑，或将以下数组保存为 `layers.json`，把图片放进项目的 `assets/layers/`，再通过 `convert 底包.wpk 输出.wpk --layers 图层项目目录` 成包。作品包内，图片位于 `LovePetConfig/assets/layers/`，数组写入 `catalog.json` 的 `layers`。

```json
[
  {"id":"sticker","name":"贴纸","asset":"assets/layers/sticker.png","plane":"front",
   "x":0.5,"y":0.35,"width":0.2,"rotation":15,"opacity":0.85,"visible":true}
]
```

- `plane` 取 `behind` 或 `front`。同一侧按数组顺序从底到顶绘制。多个图层可引用同一张图片。
- `x`、`y` 以模型画布左上角为原点，分别按模型宽、高归一化，允许 −2 至 3。`width` 按模型宽归一化，允许 0.01 至 3。图片维持长宽比。
- `rotation` 为度数，范围 −180 至 180，正值向顺时针旋转。`opacity` 为 0 至 1，`visible` 为初始可见状态。图层跟随角色的平移、缩放和旋转。每次加载衣装时重置为包内设定。
- 支持静态 PNG、JPG 和 WebP，每包最多 24 层。单图限 8 MiB、每边 4096 像素，图片合计限 32 MiB 和 2400 万像素。编号和图片主文件名由 1 至 64 个英文字母、数字、下划线或连字符组成。

### 原生工坊包与独立 LPK 制作

- 「制作工坊底包」可从素材文件夹或原生 ViewerEX LPK 创建 WPK。加密 `STM_1_0` LPK 需要原配套 `config.json`，工具保留用于读取底包的物品编号和元数据。
- Electron 工作台的原生 LPK 导出使用独立 `STD2_0` 索引，保留底包文件和动作、触控配置。以工坊 WPK 为输入时使用原索引读取资源，生成可独立打开的 LPK。
- 位移拖动项的 `Factor` 保留给 ViewerEX。校准两个播放器时，可填有限非零数值 `LuvPetFactor`，旧式字段名为 `luv_pet_factor`。LuvPet 在普通位移拖动中读取该值，缺省时沿用 `Factor`。计时按住与擦动继续使用原有系数。
- Spine 创意工坊索引记录 `type: 7`，模型配置记录 `type: 9`。模型引用 `skeleton` 和 `atlases`，各图集中的 `tex_names` 与 `textures` 按顺序对应。动作事件的 `file` 是骨骼内动画名，`sound` 是语音文件路径。

### 素材替换与导出

- 工坊底包编辑将修改写入内嵌 LPK，并生成原生 WPK。替换资源与原资源使用相同格式。
- LuvPet 扩展的 `overrides` 是从内嵌 LPK 原路径到 `LovePetConfig/` 相对路径的映射，例如 `{"Haru.2048/texture_00.png":"assets/overrides/tex.png"}`。替换文件使用解码后的数据，包内原生资源保持原样。Windows 与安卓 LuvPet 按映射加载，ViewerEX 继续加载原工坊内容。
- 覆盖支持已识别的图片、模型及动作配置、原生动作和声音。多个模型引用同一个原始路径时，所有引用都使用该路径的覆盖文件。每个不同的原始路径应使用自己的替换文件路径。工坊索引和内嵌 LPK 索引保留原貌。最多 32 个覆盖，每个 64 MiB，合计 256 MiB。
- Win 和 Android 的「通用底包」导出移除 `LovePetConfig/` 和历史 `LovePetControl/`。安卓新导入的工坊包会保留源包供导出，普通角色记录生成通用 LPK。工坊包内 ViewerEX 的 `config.json` 继续保留。

## Android 用户配置 v1

WPK 和 LPK 使用相同的演出、语音、壁纸及个人设置字段和引用标识，封装位置按[配置模块路径表](#按内容选择写入位置)映射。建议直接从 Android 导出一份同格式样包，取得衣装 ID、衣装 `flag`、条目 `flag` 及壁纸快照所需的本地模型信息。

### WPK 用户配置的索引

只要写入 `profile/` 内的文件，就要提供 `LovePetConfig/profile/profile.json`。必填 `format`、`version`、`voices`、`wallpapers`，后两个字段可以是空数组。`personal` 和其内各字段可省略。下面是最小配置索引，演出组若存在，写入同级的 `performances.json`。

```json
{
  "format": "luvpet-workshop-profile",
  "version": 1,
  "voices": [],
  "wallpapers": []
}
```

WPK 的 `voices` 仅列用户上传的语音。原声目录由底包提供，导入时合并两类语音。`profile/` 可独立添加，也可与作者清单共存。

### LPK 分享配置的索引

带配置的 LPK 使用未加密的 ViewerEX `STD2_0` 索引和模型入口。原生索引的 `encrypt` 写字符串 `"false"`。这是 ViewerEX 索引的原生字段。用户配置直接放在归档根目录下的 `LovePetConfig/`。

```text
角色.lpk
  1d862f7d02e6008f4550188a31ca654f     ViewerEX 原生索引
  lp-viewer-0.model3.json            ViewerEX 模型入口示例
  model/                             模型资源与归一化索引
  LovePetConfig/
    manifest.json                    LPK 分享配置 v1
    session.json                     角色索引、语音索引、个人设置
    performances.json                可选的演出组
    wallpapers.json                  可选的壁纸快照
    voices/                          上传的音频
    wallpaper-media/                 壁纸使用的图片和视频
```

| 路径 | 内容 |
| --- | --- |
| `LovePetConfig/manifest.json` | 必填。`format` 为 `lovepet-portable`，`version` 为 `1`。 |
| `LovePetConfig/session.json` | 必填。`catalog` 为角色工作台索引，含 `id`、`name`、`costumes` 和可选的 `voices`。每件衣装含 `id`、`flag`、`name`、`file` 及模型类型字段。Cubism 以 `cubism3: true` 区分 Cubism 3、`cubism3: false` 区分 Cubism 2，Spine 用 `spine: true`。`personal` 可选，保存收藏及当前衣装。若 `viewerPackage` 为 `true`，还应保留应用生成的 `model/plain/viewer.json`。 |
| `LovePetConfig/performances.json` | 可选，角色的演出开关和各衣装演出组 |
| `LovePetConfig/voices/` | 上传的语音，字幕记录在 `session.json` 中 |
| `LovePetConfig/wallpapers.json` | 可选，已保存的壁纸快照及其独立配置 |
| `LovePetConfig/wallpaper-media/` | 壁纸快照引用的额外图片和视频 |
| `model/` | 原生模型资源与归一化索引，每个角色一份 |
| `1d862f7d02e6008f4550188a31ca654f` | 必填的 ViewerEX `config.mlve` 索引 |
| `lp-viewer-<数字>.model.json` 或 `lp-viewer-<数字>.model3.json` | 索引声明的 ViewerEX 模型入口，模型资源直接引用同一个 `model/` 目录 |
| `lp-viewer-transparent.png` | 可选，供需要透明占位贴图的 ViewerEX 模型入口引用 |

`session.json` 内衣装的 `file`、原声的 `file` 相对 `model/` 解析。例如 `plain/role.model3.json` 对应归档成员 `model/plain/role.model3.json`。上传语音按 `LovePetConfig/voices/` 的逻辑路径解析。完整 LPK 可从安卓的「模型记录」生成，生成时同步写入 ViewerEX 入口及其素材引用。对已有 WPK 的分享直接沿用 WPK 的封装。

### 用户配置字段与标识

| 标识 | 作用域 | 使用位置 |
| --- | --- | --- |
| 角色 `catalog.id` | 角色工作台 | 壁纸快照中按角色保存的演出和收藏键 |
| 衣装的 `flag` | 当前角色 | `performances.json` 的 `groups` 键。用角色索引里的实际值 |
| 动作、表情、语音的 `flag` | 当前角色和内容类型 | `tracks.action`、`tracks.expression`、`tracks.voice` 各引用同类型条目 |
| 衣装整数 `id` | 当前角色 | `personal.costume`。演出仍以衣装的 `flag` 查找 |
| 壁纸媒体编号 | 当前角色包 | `scene[].media` 及媒体文件名主干 |

- **演出**。`enabled` 为布尔值。`groups` 的键为衣装 `flag`，值为该衣装下的演出组有序数组。每组填写 `id`、`name`、`tracks`，同一衣装里的组 `id` 保持唯一。`tracks` 可含 `action`、`expression`、`voice`，每个值为对应条目的 `flag`，未使用的轨道省略，有效演出组至少填写一条轨道。`{"enabled":true,"groups":{}}` 表示开启演出模式且暂时没有可播放的组。更改显示名称时保留各 `flag`。
- **语音和字幕**。上传语音使用 `user-voice-<小写 UUID>` 作为 `flag`，填写 `id`、`name`、`flag`、`file`、`caption` 和 `performanceOnly: true`。`file` 使用语音逻辑路径，见[字段的路径基准](#字段的路径基准)。语音 `id` 是界面编号，WPK 导入会重新分配。演出和壁纸使用 `flag`。从演出删除一条上传语音时，仍有壁纸引用的语音保留记录及音频，并标记 `archived: true`。解除所有壁纸引用后，应用才会清理这份素材。
- **壁纸**。每条记录写入 `id`、`name` 和 `snapshot`。快照包含 `model`、`costume`、`outfit`、`scene` 和 `settings`。`scene` 是由底到顶排列的图层数组，含一个 `kind: "character"`。带图片或视频的图层填写 `media`。媒体编号是 1–80 个小写字母、数字或连字符，在同一包内唯一，即使扩展名不同也要用不同编号。`settings` 的值采用应用保存的字符串。随快照保存的演出以 JSON 字符串写入 `settings["performances:<角色 ID>"]`，字符串内容和 `performances.json` 同结构。轨道按原 `flag` 查找语音。导入时重新分配壁纸及媒体编号，将 `snapshot.model` 与媒体引用改写为本机标识。
- **个人设置**。`favorites` 存收藏标识数组，最多 4096 项。`costume` 存现有衣装的整数 `id`。个人设置随角色配置导入，已保存壁纸仍使用各自的快照。
- **大小与格式**。WPK 的 `profile.json`、两种包的 `performances.json`、LPK 的 `wallpapers.json` 各限 512 KiB。上传音频使用 `.wav`、`.mp3`、`.ogg`、`.m4a` 或 `.flac`。壁纸媒体使用 `.png`、`.jpg`、`.webp` 或 `.mp4`，JPEG 的扩展名用 `.jpg`。每份音频或壁纸媒体限 64 MiB。单份 `scene` 序列化后最多 64,000 字符。

移除演出组只移除对应组。系统当前应用壁纸的状态、权限、设备本地预设编号和工坊生日设置属于本机状态。接收方可选择何时应用导入的已保存壁纸。

### 壁纸快照字段

| 字段 | 写入规则 |
| --- | --- |
| `id`、`name` | 壁纸记录的标识和显示名称，均为字符串。导入后应用为记录生成新的 `id`。 |
| `snapshot.model`、`snapshot.costume`、`snapshot.outfit` | 导出端的模型记录编号、该模型的衣装整数 ID、衣装内的外观标识。`outfit` 无选择时使用空字符串。导入时重绑 `model`，衣装及外观按原标识查找。 |
| `snapshot.scene` | 图层从底到顶排列，ID 唯一。最多 12 层，包括应用提供的默认底色和一层 `character`。图层的 `id`、`kind`、`name` 为字符串，`visible` 为布尔值。`opacity` 取 0 至 1。 |
| `scene[].scale`、`x`、`y`、`rotation` | `scale` 为倍率，0.3 至 32。`x`、`y` 为归一化偏移，向右和向下为正。角色按预览区域宽高换算，普通素材按图层宽高换算。`rotation` 为顺时针角度，使用 −180 至 180。全景图层会按全景视角解释摆位。 |
| `scene[].kind` 及专有字段 | `character` 使用快照的衣装，可用 `useModelPlacement: true` 沿用工坊模型的摆位作为基准。`image`、`video` 使用媒体编号 `media`，全景可写 `panorama: true`。`background` 使用背景色板 `color`，例如 `default`。`effect` 使用内置特效 `effect`，例如 `stars`。`widget` 可用 `widget: "clock"`。 |
| `snapshot.settings` | JSON 对象，值保存为字符串。例如 `"wallpaper-gaze": "true"`。没有保存的选项可以省略，由应用按该选项的默认值处理。 |

壁纸设置键沿用 Android 保存快照时的标识。开关值使用 `"true"` 或 `"false"`。

| 键 | 保存的选项 |
| --- | --- |
| `wallpaper-gaze`、`wallpaper-tilt`、`wallpaper-follow-page`、`wallpaper-touch-ripple` | 视线跟随、背景微动、背景随页、触控涟漪。 |
| `captionCardsEnabled`、`touchMenuEnabled`、`thirdPartyMenuEnabled`、`nativeMenuEnabled`、`interactionFavoritesOnly` | 字幕、触控菜单相关开关和仅播放收藏。沿用应用导出的各项取值。 |
| `theme` | 应用导出时的主题标识。 |
| `performances:<角色 ID>`、`favorites:<角色 ID>` | 保存时的演出配置和收藏列表，分别以 JSON 对象字符串和 JSON 数组字符串写入。`<角色 ID>` 取 `catalog.id`。 |
| `workshop-variables` | 应用保存的原生工坊变量状态，使用应用导出的 JSON 字符串。 |

`snapshot.settings` 描述该份壁纸保存时的状态。`profile.json` 或 `session.json` 的 `personal` 描述当前模型记录。应用保存壁纸时封存快照，导入配置只恢复记录，接收方可在「已保存的壁纸」中预览和应用。

### 跨模块引用示例

下面用物品编号 `123` 演示一条上传语音和两份已保存壁纸。示例从有效工坊底包开始，保留其 `config.json`、内嵌 LPK 和原配封面，添加以下四个归档成员。

```text
123/LovePetConfig/profile/profile.json
123/LovePetConfig/profile/performances.json
123/LovePetConfig/profile/voices/greeting.wav
123/LovePetConfig/profile/wallpaper-media/stage-room.webp
```

`performances.json` 为一套衣装绑定一条上传语音。示例的 `viewer-costume-1` 对应一套 ID 为 `1` 的工坊衣装。制作时从实际角色索引取得衣装的 `flag` 和 `id`。

```json
{
  "enabled": true,
  "groups": {
    "viewer-costume-1": [
      {
        "id": "greeting",
        "name": "登场问候",
        "tracks": {"voice": "user-voice-8a3d3b6f-e60f-4ee2-96e8-38eef8f5cd74"}
      }
    ]
  }
}
```

完整的 WPK `profile.json` 如下。两份壁纸使用各自的名称和摆位，共用 `stage-room.webp` 及「登场问候」语音。每份快照的 `settings` 保存当时的演出 JSON 字符串，后续编辑 `performances.json` 时，已保存壁纸仍按快照播放。`settings` 键中带 `viewer_` 的值是这里示例角色的 `catalog.id`，实际制包时从该角色的记录取值。`snapshot.model` 是导出端的模型记录编号。`costume` 为衣装整数 ID，`outfit` 取该衣装的实际值。

```json
{
  "format": "luvpet-workshop-profile",
  "version": 1,
  "voices": [
    {
      "id": 7,
      "name": "登场问候",
      "flag": "user-voice-8a3d3b6f-e60f-4ee2-96e8-38eef8f5cd74",
      "file": "LovePetConfig/voices/greeting.wav",
      "caption": "晚上好。",
      "performanceOnly": true
    }
  ],
  "wallpapers": [
    {
      "id": "stage-a",
      "name": "舞台一",
      "snapshot": {
        "model": "d9a19138-1581-4692-9e5c-94803cb0fe44",
        "costume": 1,
        "outfit": "",
        "scene": [
          {"id": "stage-art", "kind": "image", "name": "舞台背景", "media": "stage-room", "scale": 1, "x": 0, "y": 0, "rotation": 0, "opacity": 1, "visible": true},
          {"id": "character", "kind": "character", "name": "角色", "scale": 0.82, "x": 0, "y": -0.04, "rotation": 0, "opacity": 1, "visible": true}
        ],
        "settings": {
          "wallpaper-gaze": "true",
          "performances:viewer_202cb962-ac59-375b-964b-07152d234b70":
            "{\"enabled\":true,\"groups\":{\"viewer-costume-1\":[{\"id\":\"greeting\",\"name\":\"登场问候\",\"tracks\":{\"voice\":\"user-voice-8a3d3b6f-e60f-4ee2-96e8-38eef8f5cd74\"}}]}}"
        }
      }
    },
    {
      "id": "stage-b",
      "name": "舞台二",
      "snapshot": {
        "model": "d9a19138-1581-4692-9e5c-94803cb0fe44",
        "costume": 1,
        "outfit": "",
        "scene": [
          {"id": "stage-art", "kind": "image", "name": "舞台背景", "media": "stage-room", "scale": 1, "x": 0, "y": 0, "rotation": 0, "opacity": 1, "visible": true},
          {"id": "character", "kind": "character", "name": "角色", "scale": 1, "x": 0.15, "y": 0, "rotation": 0, "opacity": 1, "visible": true}
        ],
        "settings": {
          "wallpaper-gaze": "false",
          "performances:viewer_202cb962-ac59-375b-964b-07152d234b70":
            "{\"enabled\":true,\"groups\":{\"viewer-costume-1\":[{\"id\":\"greeting\",\"name\":\"登场问候\",\"tracks\":{\"voice\":\"user-voice-8a3d3b6f-e60f-4ee2-96e8-38eef8f5cd74\"}}]}}"
        }
      }
    }
  ],
  "personal": {"costume": 1}
}
```

用同一配置制作标准 LPK 时，`voices` 并入 `session.json` 的 `catalog.voices`，每条语音 `id` 在该数组内唯一。`personal` 写入 `session.json`。`wallpapers` 数组作为 `wallpapers.json` 的根值，`performances.json` 和素材写入[对应的 LPK 目录](#lpk-分享配置的索引)。语音的逻辑 `file` 和壁纸的 `media` 保持原值。要将演出也固定在壁纸里，在对应快照的 `settings["performances:<角色 ID>"]` 写入保存时的演出 JSON 字符串，其中角色 ID 取 `catalog.id`。

## 导出与异常处理

| 导出选项 | WPK | LPK |
| --- | --- | --- |
| 通用底包 | 移除附加目录，保留原生封面、索引、内嵌 LPK 及其他原生成员 | 保留标准 ViewerEX 索引、模型入口及其必需素材 |
| 带 LuvPet 配置 | Tool 生成作者扩展。Android 写入当前用户配置并保留有效的作者扩展。Windows 可随源包保留原有配置 | Android 随标准模型入口写入用户配置。Windows 可随源包保留原有配置 |

**底包导入和配置恢复分别判定。** 两种导出结果都必须能通过 ViewerEX 原生入口加载。WPK 重新归档可改变压缩方式、成员顺序或增加必要的物品编号目录。比较原生成员内容时，使用解压后的单文件字节，分别核对封面、`config.json` 和整份内嵌 LPK。

| 导入情况 | Android | Windows |
| --- | --- | --- |
| 只有可用底包 | 加载模型及原生交互 | 加载模型及原生交互 |
| WPK 作者扩展或用户配置验证失败 | 丢弃整次配置暂存，重新加载底包 | 作者扩展独立校验。扩展无效时加载底包。用户配置作为随包转存的数据 |
| LPK 分享配置验证失败 | 从 LPK 的原生索引和模型入口载入 | 直接读取原生入口，随包用户配置由接收方 Android 校验 |
| 底包索引、模型入口或必需素材无法读取 | 报告模型导入失败 | 报告模型导入失败 |

Android 将 WPK 的作者扩展和用户配置暂存在同一次导入中，已附加部分均通过校验后才提交。遇到未知版本、作者清单哈希失配或缺少壁纸媒体时，清理暂存内容，从原生入口重载，并在导入结果标记 `configSkipped`。该标记表示配置被跳过，原生模型已经导入。Windows 单独校验作者扩展。导入已保存的壁纸只恢复记录，应用时机由接收方选择。

Tool 新建或修改 WPK 作者扩展时，校验作者清单、底包绑定和作者素材。`profile/` 属于 Android，Tool 更新作者扩展时逐个复制其中成员。验证配置能否恢复时，以 Android 导入结果为准。Windows 转存的用户配置同样交给接收方 Android 校验。

### 开发验收

1. 用实际工坊 WPK 验证原生包、带配置包和剥离配置后的包，核对 ViewerEX 的渲染及原生互动。Cubism 和 Spine 各跑一次。
2. 给同一份 WPK 添加作者扩展，逐项比较原生索引、封面和内嵌 LPK。核对两端 LuvPet 的触控、贴纸或覆盖资源读取。
3. 在 Android 保存演出、语音字幕及壁纸，导出后重新导入。检查演出和壁纸沿用同一语音 `flag`，两份壁纸共用同一媒体编号时在包内仅有一份对应文件。再从非 WPK 模型记录导出 LPK，检查同类数据的恢复及 ViewerEX 的模型入口。
4. 单独改动可选配置的版本、作者哈希或素材引用，保留相同的原生底包。确认原生模型仍能导入。随后单独移除必需的原生成员，确认导入失败。

在 Tool 仓库根目录执行以下命令。`inspect` 用来查看包信息。对 WPK 执行 `verify` 校验作者扩展、底包绑定和作者素材。Tool 更新作者扩展时透传 WPK 的 `profile/`，其中演出、语音与壁纸的恢复结果以 Android 实导为准。对分享 LPK 执行 `verify` 可检查原生入口、模型素材和壁纸媒体引用。最后把原生 WPK 和配置版分别导入 ViewerEX，核对显示与原生交互。

```powershell
python -m unittest discover -s tests -v
python role_builder.py inspect 角色.wpk
python role_builder.py verify 带作者扩展.wpk
python role_builder.py strip-control 带作者扩展.wpk 通用底包.wpk
python role_builder.py verify 安卓分享.lpk
```

## GitHub 工坊发行索引

Garupa 和 OurNotes 的 Workshop 仓库随角色包发行单独上传列表 `catalog.json`。这个索引由 Android 工坊页面读取。根对象的 `version` 是发行标签，`models` 列出 `id`、`name`、`group`、`file`、`bytes`、`entry` 和 `cover`。`file` 与发行附件同名，`bytes` 为实际字节数，`entry` 和 `cover` 指向角色介绍与封面。包内的 `LovePetConfig/catalog.json` 由 LuvPet 导入器读取，保存该角色的作者扩展。

## 原生动作时间条件

LuvPetTool 的「动作事件」把时间条件写入 ViewerEX 认可的原生模型配置。Cubism 3 使用 `TimeLimit` 和 `Ignorable`。Cubism 2 与 Spine 使用 `time_limit` 和 `ignorable`，内部字段也用小写。

| Cubism 3 字段 | 值 |
| --- | --- |
| `Month` · `Day` | 月为 1–12，日为 1–31 |
| `Hour` · `Minute` | 小时为 0–23，分钟为 0–59 |
| `Sustain` | 从匹配时刻起的持续分钟数。开始时刻包含在时段内，结束时刻起停止选取。省略或为 0 时按当前日历字段匹配 |
| `Birthday` | 布尔值。启用时使用应用设置里的生日月日，并继续检查时分 |

月、日、时、分可以省略或用 `-1` 留空。LuvPet 按本地时间检查动作，可匹配跨午夜的时段。事件按包内顺序加入候选。遇到首个可执行的限时事件后，后续标记 `Ignorable` 的普通事件会跳过，先前已加入的事件继续参与按权重选择。制作「限时动作优先，平时播放普通动作」时，在 Tool 的「动作事件」用「上移」或「下移」把限时事件排在同组普通事件前，再给普通事件勾选这个字段。生日设置只存本机，导出角色包和壁纸配置时省去该设置。

Cubism 3 使用 `Tick` 或 `Tick<分钟>`，Cubism 2 和 Spine 使用 `tick` 或 `tick_<分钟>`。省略分钟表示每分钟一次，指定值范围为 1–60。多个组同时到期时，从至少有一条可执行事件的组中等概率选一组，再按所选组内的事件比重抽取一条。Tool 的「组内比重」写入原生 `Weight` 或 `weight`，范围为 1–999，省略时为 1。

Cubism 3 的主待机组写作 `Idle`，Cubism 2 写作 `idle`。副图层在组名后加层号，例如 `Idle#2`。各层独立选取满足条件的事件，再按权重抽取。选中的事件执行变量操作和动作。待机事件的 `MotionDuration` 或 `motion_duration` 以毫秒指定该次待机占用动作层的时长，省略时跟随动作本身。待机让位于同一层的普通互动。

非循环的普通 Cubism 动作可以用 `MotionDuration` 或 `motion_duration` 为结束指令和后续动作指定等待时长。自然播完或显式 `stop_mtn` 后，当前事件仍按原定时间接续，同层自动待机最早在这段时间结束后开始。其他同层动作开始时会接管本层，取消旧事件尚未执行的结束指令。重复触发同一动作也以最后一次触发为准。卸载模型会取消其待执行的结束指令。

Cubism 3 的原生久置动作组写作 `LeaveX_Y_Z`，Cubism 2 写作 `leave_X_Y_Z`。三个数字使用正整数，单位为秒。X 是可触发前需要达到的久置时长，Y 和 Z 是随机间隔的下限和上限，两端都可取，Z 须大于或等于 Y。模型每秒检查一次，从达到 X 的那次空闲检查开始累计间隔。`Leave3_2_2` 在第 3 秒达到门槛，在第 4 秒首次触发。普通动作会清空累计进度，检查仍沿用原有的每秒节奏。按模型配置的声明顺序采用第一个格式有效的久置组，多条候选动作放在这组内。久置组写入原生模型配置，随 WPK 或 LPK 底包导出。

同一次主待机最多自动触发一次久置。主待机换成下一次播放，或普通动作播放完成后，可再次触发。只有副图层待机时，久置继续按组内间隔触发。`motions disable Idle` 停止选择后续主待机，已播放的片段继续。要立刻结束当前主待机，可再执行 `stop_mtn 0`。[ViewerEX 模型配置](https://live2d.pavostudio.com/doc/zh-cn/live2d/model-config/)

要制作摇晃动作，在 Tool 的「动作事件」中将 Cubism 3 动作组命名为 `Shake`，Cubism 2 和 Spine 使用 `shake`。动作随工坊底包导出。支持加速度传感器的 Android 设备可在当前活动的模型预览、桌宠或动态壁纸中触发。

[EX Studio Live2D 编辑器](https://live2d.pavostudio.com/doc/zh-cn/exstudio/live2d-editor/) · [EX Studio Spine 编辑器](https://live2d.pavostudio.com/doc/zh-cn/exstudio/spine-editor/)

## Cubism 3 表情与动作层

原生动作事件的 `Expression` 填写模型 `FileReferences.Expressions` 中的 `Name`。指令 `set_exp` 则填写表情文件路径，可直接调用底包里的表情文件。事件按动作组层号播放表情，例如 `Tap#3` 使用第 3 层。`clear_exp 3` 清除第 3 层，`clear_exp` 清除默认的第 0 层。其他表情层继续生效。[ViewerEX 动作配置](https://live2d.pavostudio.com/doc/zh-cn/live2d/model-config/#motions)

先计算普通动作，再按表情层从低到高应用。清除时使用表情文件的 `FadeOutTime`，单位为秒。覆盖参数把表情目标值线性降到 0，到期后交回下层。叠加与乘算参数逐步撤销当前层的加量或倍率，保留下方轨道的值。

同一层换表情时，使用新表情的 `FadeInTime` 作为交接时间，单位为秒。新表情线性进入，刚被替换的表情从满权重线性退出。再次切换时，只保留新表情和它刚替换的那一条。将 `FadeInTime` 设为 0，可在一帧内完成切换。交接途中执行 `clear_exp` 时，正在退出的表情立即结束，当前表情按它自己的 `FadeOutTime` 退出。清除尚未结束时选中另一表情，会结束清除过渡并按新表情的时长开始淡入。

在 LuvPetTool 的「动作事件」用「关联表情」选择已有表情名。导出 WPK 或 LPK 时，事件字段和表情素材随 ViewerEX 原生底包保存。在「开始指令」或「结束指令」可填写清除表情的指令。

## Cubism 2 表情队列

模型根级的 `expressions` 数组用 `name` 声明表情名，用 `file` 指向原生 `.exp.json`。在 LuvPetTool 的「动作事件」选择「关联表情」，将名称写入该事件的 `expression`。使用 `set_exp` 指令时填写文件路径。

同一模型共用一条表情队列。来自不同动作层的表情依次接替，上一条按文件的 `fade_out` 退出，下一条按 `fade_in` 进入，单位均为毫秒。先计算动作参数，再按表情参数的 `calc` 应用 `set`、`add` 或 `mult`。

`clear_exp` 立即清空该模型的表情队列，并恢复当前动作的参数。省略参数、填写非负层号或填写无法解析为层号的文本，都会清空该队列。负整数参数保留当前表情。

## Cubism 固定值控制器

Cubism 工坊包中的 `Controllers.ParamValue` 为参数提供固定值，`Controllers.PartOpacity` 为部件提供固定不透明度。每项的 `Ids` 可绑定多个目标。参数值按模型参数范围应用，部件不透明度按 0 至 1 应用。`Hidden` 只影响 ViewerEX 编辑面板的显示，隐藏项仍作用于模型。Windows 与安卓 LuvPet 读取这些原生配置。同一目标同时有固定值和动作锁定时，固定值优先，其他目标继续执行动作指令。部件解锁时恢复锁定前的不透明度，后续动作和控制器可继续更新它。[ViewerEX Cubism 控制器](https://live2d.pavostudio.com/doc/zh-cn/live2d/model-config/#controllers)

`Controllers.ArtmeshOpacity` 和 `Controllers.ArtmeshColor` 使用 `Items[].Ids` 指定原生网格。`Value` 分别为 0 至 1 的不透明度及打包为十进制整数的 RGB，例如红色 `16711680`、蓝色 `255`。网格透明度与所属部件的不透明度共同决定显示结果，也影响普通触控区的命中。原生 `IgnoreVisibility` 允许透明触控区仍然命中。`artmesh_colors` 和 `artmesh_opacities` 的 `lock`、`set` 会覆盖对应初始值。网格解锁后保留最后写入的外观，后续指令可以继续更新。[EX Studio Live2D 手册](https://live2d.pavostudio.com/doc/zh-cn/exstudio/live2d-editor/#%E7%BD%91%E6%A0%BC%E9%80%8F%E6%98%8E%E5%BA%A6)

网格指令的值可用数字、`$变量名` 或 `@参数名`。指令执行时读取当时的数值，颜色去掉小数部分后按打包 RGB 解读。找不到引用时保留当前外观。网格指令直接切换，省略时长、写 `0` 或附加时长时结果相同。Cubism 原生动作可用 `VarFloats` 的 `Type: 2` 条目赋值，例如 `{"Name":"tint","Type":2,"Code":"assign 65535.8"}`，再用 `artmesh_colors set ArtMesh215 $tint` 应用颜色。[ViewerEX 动作配置](https://live2d.pavostudio.com/doc/zh-cn/live2d/model-config/#motions)

在 LuvPetTool 的「Cubism 控制器」选择控制器类型，按设置项填入 `Name`、可选 `Text`、绑定的 `Ids` 和初始 `Value`。每行可填一个原生 ID，多个 ID 共用一个初始值。启用状态保存在 `Enabled`，隐藏状态保存在该项的 `Hidden`。`ParamValue` 的 `KeyValues` 按作者顺序存放 `{ "Key": "显示名", "Value": 数值 }`，供 ViewerEX 的用户面板选择。工具将百分比换算为 0 至 1，将颜色换算为十进制 RGB。点击「使用控制器设置」写入底包草稿，导出时写入原生模型配置。[ViewerEX 控制器字段](https://live2d.pavostudio.com/doc/zh-cn/live2d/model-config/#controllers)

LuvPet Windows 和 Android 在模型预览的「模型调整」显示启用且可见的设置项。带 `KeyValues` 的参数按原生顺序切换。初始值与预设精确匹配时选中对应项，未匹配时选中第一项。自由参数和不透明度使用滑杆，网格颜色使用选色器。同组的 `Ids` 共用一次调整。隐藏项继续作用于模型。手动调整属于当前预览实例，重新加载时应用包内设定。[EX Studio Live2D 手册](https://live2d.pavostudio.com/doc/zh-cn/exstudio/live2d-editor/)

## Cubism 浮点变量

在 LuvPetTool 选择「动作事件」，展开该事件的「浮点变量」。填写变量名或 `@参数名`，随后写入一条条件或操作，例如 `equal 0`、`assign 1`。条件决定事件是否能触发，事件选中后执行赋值等操作。工具根据动作类型写入原生规则，随工坊 WPK 或独立 LPK 导出。[EX Studio 浮点变量示例](https://live2d.pavostudio.com/doc/zh-cn/exstudio/live2d-editor-tutorial/)

用 `@参数名` 作为动作条件或赋值来源时，LuvPet 读取当前模型最近一帧的合成参数，包括动作副层的结果。每个模型只采集该角色的动作变量和指令引用到的参数。

| 模型 | 规则数组 | 条件示例 | 操作示例 |
| --- | --- | --- | --- |
| Cubism 3 及更新版本 | `VarFloats` | `{"Name":"phase","Type":1,"Code":"equal 0"}` | `{"Name":"phase","Type":2,"Code":"assign 1"}` |
| Cubism 2 | `var_floats` | `{"name":"phase","type":0,"code":"equal 0"}` | `{"name":"phase","type":2,"code":"assign 1"}` |

## Cubism 参数循环

在 LuvPetTool 的「Cubism 控制器」选择「参数循环」。每项填写至少一个参数 ID，线性和正弦类型还要填写循环时长。每项可单独启用、调整顺序或移除。完成后点「使用控制器设置」，再导出角色包。需要用原生事件按名称开关循环时，填写名称并在事件中使用 `param_loop enable 名称` 或 `param_loop disable 名称`。

Cubism 3 及更新版本写入 `Controllers.ParamLoop.Items`，Cubism 2 写入 `controllers.param_loop.items`。单个参数可以写为 `Id` 或 `id`。多个参数使用 `Ids` 或 `ids` 数组。未填写的数值范围沿用模型的对应参数边界。

| 字段 | 用途 |
| --- | --- |
| `Type` / `type` | `0` 线性、`1` 正弦、`2` 随机、`3` 线性往返、`4` 反向线性、`5` 反向往返 |
| `Duration` / `duration` | 线性和正弦的循环时长，单位毫秒。随机类型可省略 |
| `MinValue` / `min_value`、`MaxValue` / `max_value` | 循环的参数取值范围 |
| `MinInterval` / `min_interval`、`MaxInterval` / `max_interval` | 线性及往返类型的循环间隔，单位毫秒 |
| `BlendMode` / `blend_mode`、`Weight` / `weight` | 覆盖、相加或相乘。权重取 0 至 1 |
| `Enabled` / `enabled`、`TimeSync` / `time_sync` | 启用循环。线性类型可根据系统时间初始化相位 |

已运行的线性和往返循环停用时只停止输出，重新启用时接续当前相位。未启用时间同步时，无间隔循环跟随模型时钟，带间隔的循环在首次启用时起算。启用时间同步的线性和往返循环首次输出时按系统时间确定相位。

正弦按模型的播放时钟推进，重新启用时接续当前时钟的相位。随机在取值范围内连续变化，时长字段不参与速度计算。这些设置属于原生底包，随 WPK 和 LPK 导出。已有循环的未编辑字段随模型保留。[ViewerEX 参数循环字段](https://live2d.pavostudio.com/doc/en-us/live2d/model-config/#controllers)

## Cubism 触控拖动

在「Cubism 控制器」选择「触控拖动」。为每项填写参数 ID，并从模型的触控区选择绑定目标。工坊原包也可用规则名称匹配触控区，读取和编辑时保留这种写法。完成后点「使用控制器设置」，再导出原生 WPK 或 LPK。

Cubism 3 及更新版本将规则写入 `Controllers.ParamHit.Items`，Cubism 2 写入 `controllers.param_hit.items`。同时保留原有触控区与动作组。

| 字段 | 用途 |
| --- | --- |
| `Name` / `name`、`Id` / `id`、`HitArea` / `hit_area` | 规则名称、参数 ID 和触控区名称 |
| `Type` / `type`、`Axis` / `axis` | 拖动或抚摸，水平或垂直 |
| `Factor` / `factor`、`Weight` / `weight` | 参数变化系数和权重，省略时分别使用 0.01 和 1。负系数反转变化方向 |
| `MinValue` / `min_value`、`MaxValue` / `max_value` | 参数变化的下限和上限。省略时沿用模型参数范围 |
| `LockParam` / `lock_param`、`Release` / `release`、`ReleaseType` / `release_type` | 松手保留，或按指定时长和曲线恢复。省略 `Release` 或使用旧包的 `-1` 时按 100 毫秒恢复，明确写 `0` 时立即恢复 |
| `BeginMtn`、`EndMtn`、`MinMtn`、`MaxMtn` | 开始、结束、达到最小值及达到最大值时使用的事件。Cubism 2 分别写作 `begin_mtn`、`end_mtn`、`min_mtn`、`max_mtn` |
| `Enabled` / `enabled`、`LowPriority` / `low_priority` | 启用此项，以及在物理效果之前写入参数 |

事件可填动作组名称，也可填 `动作组:事件名`。这些规则放在原生模型配置内，模型素材与 LuvPet 附加配置各自按原有协议封装。[ViewerEX 触控参数字段](https://live2d.pavostudio.com/doc/en-us/live2d/model-config/#controllers)

## Cubism 参数触发

在「Cubism 控制器」选择「参数触发」。一项绑定一个参数 ID，可以为同一参数添加多条阈值。每条阈值选择正向、反向或双向，并填写要触发的动作组或 `动作组:事件名`。完成后点击「使用控制器设置」，随原生 WPK 或 LPK 导出。[EX Studio 参数触发](https://live2d.pavostudio.com/doc/zh-cn/exstudio/live2d-editor/)

| 层级 | Cubism 3 及更新版本 | Cubism 2 |
| --- | --- | --- |
| 控制器 | `Controllers.ParamTrigger` 的 `Enabled`、`Items` | `controllers.param_trigger` 的 `enabled`、`items` |
| 参数项 | `Name`、`Id`、`Items` | `name`、`id`、`items` |
| 阈值 | `Value`、`Direction`、`Motion` | `value`、`direction`、`motion` |

原生阈值的方向编号为 0 正向、1 反向、2 双向。ViewerEX 的阈值动作使用原生 `Items` 或 `items`。LuvPet 可继续读取旧包的 `TriggerValues` 或 `trigger_values`。在制作工具应用编辑时，旧字段会转换为原生字段，旧编号 1、2、0 分别转换为原生编号 0、1、2，触发方向保持一致。

## Cubism 区域触发

在「Cubism 控制器」选择「区域触发」。选择模型里已定义的目标区域，逐行填写与它比较的触发区域名称，并填写进入或离开时要执行的动作。动作可写动作组或 `动作组:事件名`。[EX Studio 区域触发](https://live2d.pavostudio.com/doc/zh-cn/exstudio/live2d-editor/)

| 层级 | Cubism 3 及更新版本 | Cubism 2 |
| --- | --- | --- |
| 控制器 | `Controllers.AreaTrigger` 的 `Enabled`、`Items` | `controllers.area_trigger` 的 `enabled`、`items` |
| 区域项 | `Name`、`TargetArea`、`TriggerAreas`、`EnterMtn`、`ExitMtn` | `name`、`target_area`、`trigger_areas`、`enter_mtn`、`exit_mtn` |

`TargetArea` 是一个区域名称，`TriggerAreas` 是区域名称字符串数组，例如 `["左手", "右手"]`。Tool 应用编辑时会将 LuvPet 兼容读取的区域对象转成名称。每个触发区域分别记录与目标的重叠状态。停用参与检测的区域会保留该状态，重新启用时按当时的位置继续检测。区域触发规则随原生模型配置导出。

LuvPet 已通过两代 Cubism 的区域触发回归。ViewerEX Windows 实测执行了新版 Cubism 的规则。测试用 Cubism 2 模型可载入并执行对照动作，区域进入和离开记录均为零。

## 原生 Spine 工坊配置

Spine 创作可用 LuvPetTool 生成原生 WPK 或 LPK。Android 可将 Spine LPK 或模型 JSON 重新导出为标准 LPK。骨骼、图集、贴图和原生语音放在 `model/`，原生动画事件的 `file` 保留骨骼内的动画名。两端的 Spine 触控读取原生骨骼区域。`catalog.json` 的触控接管目前适用于 Cubism。

骨骼解析取决于应用构建所带的运行库。使用多版本 Pixi Spine 构建时，Windows 与 Android 接受 3.7 JSON，以及 3.8、4.0、4.1 的 JSON 和二进制骨骼。3.7 二进制和 4.2 目前会显示实际的骨骼版本和兼容提示。

Spine 骨骼区域由原生模型 JSON 的 `hit_areas` 定义。Tool 可编辑点击 `motion`、按下 `down_mtn`、松开 `up_mtn`、鼠标进入 `enter_mtn`、鼠标离开 `exit_mtn` 和命中顺序。动作引用可使用动作组或 `动作组:事件名`。重叠区域按 `sorting` 选出优先级最高的启用区域，并兼容 `order`。松开沿用按下时命中的启用区域，指针已移出时也能执行。Android 手指取消或变为多指操作时清除按下状态。

原生事件可用 `hit_areas enable Head` 或 `hit_areas disable Head` 切换指定区域。省略区域名时统一启用或禁用当前模型的全部区域，并覆盖此前的单区开关。随后可继续单独切换指定区域。区域关闭后，同位置会按优先级选择仍启用的区域。没有可用区域时，仍可点击模型触发全局 `tap`。

`motions enable tap:Wave` 和 `motions disable tap:Wave` 控制指定事件，只写动作组名可控制整组。关闭整组会阻止该组成员参加后续选择，已经播放的动画继续按原规则结束。开关状态属于当前加载的模型实例。[EX Studio Spine 指令手册](https://live2d.pavostudio.com/doc/zh-cn/exstudio/spine-editor/)

`leave_<启动秒数>_<最小间隔>_<最大间隔>` 在只播放待机时触发，三个数字均以秒为单位。例如 `leave_30_10_20` 表示闲置 30 秒后开始，后续触发间隔在 10 至 20 秒之间。正常动作可接管闲置轨道，闲置计时从正常动作结束后重新开始。

Spine 的动画进度指令写在原生事件的 `command` 或 `post_command`，在 LuvPetTool 中对应「开始指令」和「结束指令」。轨道编号为 0–31。乌琳工坊 Spine 3.8 素材在 ViewerEX 的实测表明，指令数值按从片段起点算起的秒数读取，输入范围为 0–1。过渡时长为毫秒，省略时为 300，显式填写 0 即时生效。

- `animations lock 2 0.5 300` 在 300 毫秒内把第 2 轨定位到 0.5 秒并保持。
- `animations set 2 0.25 0` 把第 2 轨直接定位到 0.25 秒，随后按事件倍速继续播放。
- `animations unlock 2` 解除指定轨道的锁定，`animations unlock` 解除全部锁定。LuvPet 解锁时按实测的续播间隔衔接。自然播放结束后才执行非循环事件的后置指令与下一动作。

这些指令属于原生底包。工具会按原文写入 WPK 和 LPK。浮点变量对 `@动画名` 的访问使用下文定义的归一化范围。[EX Studio Spine 指令手册](https://live2d.pavostudio.com/doc/zh-cn/exstudio/spine-editor/)

Spine 皮肤名称来自骨骼文件。使用 `skins set base` 替换当前皮肤组合，`skins add jacket,hat` 叠加，`skins remove hat` 从组合移除。多个名称用逗号分隔，含空格的名称用反斜杠转义。同一插槽和附件名由后加入的皮肤覆盖。默认在切换时用新皮肤重置插槽，再按当前动画更新。命令尾部添加 `0` 可保留当前插槽状态，例如 `skins add hat 0`。皮肤资源和指令随原生底包导出。

用 `slot_opacities lock Hair,Clasp 0.3 500` 在 500 毫秒内将两个插槽的不透明度设为 0.3 并持续写入。目标填写骨骼文件中的插槽 ID，多个 ID 以逗号分隔。不透明度为 0–1，省略时长为 300 毫秒，显式写 `0` 当帧生效。`set` 到达目标后结束写入。`slot_opacities unlock Hair,Clasp` 解除指定插槽的锁定，省略目标则全部解除。有 `controllers.slot_opacity.items[].ids` 和 `value` 定义的插槽回到配置值，其余插槽保持最后写入的值，直到后续动画或指令改写。`slots` 是 `slot_opacities` 的兼容写法。Tool 将这些指令写在原生动作的「开始指令」或「结束指令」。[EX Studio Spine 指令手册](https://live2d.pavostudio.com/doc/zh-cn/exstudio/spine-editor/)

`slot_colors lock Hair,Clasp 16711680` 将两个插槽的 RGB 通道切换到红色，保留各自的不透明度。颜色用打包的十进制 RGB 值，例如红色 `16711680`、绿色 `65280`、蓝色 `255`、白色 `16777215`。支持 `lock`、`set` 和 `unlock`。解锁时，有颜色预设的插槽恢复预设，其余插槽保留当前颜色，直到动画或指令改写。预设写在 `controllers.slot_color.items`，其中 `ids` 指定插槽，`value` 写初始颜色。如果提供 `key_values`，初始颜色按其中的 `value` 精确匹配，未匹配时采用第一项。动作指令通过 Tool 的「开始指令」和「结束指令」写入原生包。[EX Studio Spine 指令手册](https://live2d.pavostudio.com/doc/zh-cn/exstudio/spine-editor/)

在 LuvPetTool 的原生工坊编辑器选中 Spine 模型，展开「插槽颜色」，可编辑颜色项的名称、显示名称、插槽、初始颜色、可见性和色板顺序。骨骼为 JSON 时可从 `slots[].name` 选择插槽。二进制骨骼可手动填入插槽 ID，每行一个。点击「使用颜色设置」写入当前底包草稿，再导出 WPK 或 LPK。`enabled` 控制整个颜色控制器是否启用。每个颜色项使用 `name`、可选的 `text` 和 `hidden`、`ids` 和 `value`。色板项按顺序写入 `key_values`，使用 `key` 写显示名称，使用 `value` 写十进制 RGB。以上字段属于 ViewerEX 原生模型配置。[EX Studio 控制器字段](https://live2d.pavostudio.com/doc/zh-cn/exstudio/spine-editor/#%E6%8F%92%E6%A7%BD%E9%A2%9C%E8%89%B2)

在 LuvPetTool 的「插槽透明度」编辑不透明度项目。`controllers.slot_opacity.enabled` 控制启用状态。`items` 的每项使用 `name`、可选的 `text` 和 `hidden`、`ids` 及初始不透明度 `value`。工具以 0% 至 100% 显示和录入，导出时按 0 至 1 写入原生模型 JSON。

Windows 与安卓 LuvPet 可在模型预览打开「插槽调整」。有 `key_values` 的颜色项按作者顺序切换，未设色板的颜色项可选任意 RGB。透明度项用滑杆调整所绑定的插槽组。`hidden` 项仍应用初始值，面板会省略该操作项。颜色和不透明度独立调整，选值随当前预览实例。重新载入模型时使用包内初始值。原生 `lock` 命令优先，解除后恢复手选值，透明度沿用解锁过渡。[EX Studio 插槽控制器](https://live2d.pavostudio.com/doc/zh-cn/exstudio/spine-editor/#%E6%8F%92%E6%A7%BD%E9%80%8F%E6%98%8E%E5%BA%A6)

带动作配置的 Spine 模型加载时执行 `start`，待机由包内声明的 `idle` 或 `idle#N` 组决定。只声明手动动作时，初始姿势保持到第一次动作触发。

Spine 动作事件可填写 `language` 和 `pre_mtn`，在 LuvPetTool 中对应「语言」与「前置事件」。语言支持 `en`、`zhs`、`zht`、`ja`、`ru`。LuvPet 按当前系统语言优先选取动作组中匹配的可用事件，缺少匹配时使用未标注语言的事件。按名称或用 `start_mtn` 调用时同样检查语言。`pre_mtn` 匹配上一次触发的事件，可写动作组名或 `组名:事件名`。自动恢复待机保留这项记录。需要在播放结束后接续时，由上一事件的 `next_mtn` 发起调用。

Spine 动作事件的 `var_floats` 是规则数组，每项含 `name` 与 `code`。条件如 `{"name":"mode","code":"equal 0"}`，选中后可用 `{"name":"mode","code":"assign 1"}` 更新变量。按组抽选或按名调用都检查全部条件，只有执行的事件会应用操作。可在无动画时执行纯变量事件。`$名称` 引用另一个变量，`rand(min,max)` 和 `randf(min,max)` 分别取整数与浮点数。`@动画名` 读写同名活动动画的 0–1 进度，同名动画并存时使用最高轨。普通变量沿用本机工坊存档，`init` 只为缺少的变量赋初值。LuvPetTool 的「浮点变量」将规则写入原生底包。[EX Studio Spine 教程](https://live2d.pavostudio.com/doc/en-us/exstudio/spine-editor-tutorial/)

Spine 的原生好感度由 `controllers.intimacy_system` 管理。设置 `enabled: true` 后，在首次加载使用 `init_value`，并按 `min_value`、`max_value` 限制数值。`bonus_active`、`bonus_inactive` 是每完整分钟的变化量。LuvPet 按本地日期计算正向奖励上限 `bonus_limit`，其中 `-1` 为不限。模型卸载、重新载入时通过工坊本机存档补算期间变化。动作事件的 `intimacy.min`、`max`、`equal` 用于筛选，`bonus` 在触发时更新好感度。控制器的 `items` 可按动画 `id` 显示进度，并设置 `min`、`max`、`inverted`、`weight` 与 `blend_mode`。LuvPetTool 可编辑数值设置和动作门槛，导出时保留原有显示动画项。[EX Studio Spine 手册](https://live2d.pavostudio.com/doc/en-us/exstudio/spine-editor/)

Spine 动作事件使用 `sound_channel` 选择 0–2 声道，默认 0。`sound_volume` 范围为 0–1，`sound_loop` 控制循环。`sound_delay`、`text_delay`、`text_duration` 以毫秒为单位。LuvPetTool 在原生底包的动作事件中编辑这些字段。用 `stop_sound 1` 中止指定声道，`stop_all_sounds` 中止全部声道。用 `mute_sound 1` 静音，`unmute_sound 1` 恢复事件的音量。`hide_text` 清空当前字幕，并取消已排定的字幕显示。中止声道会解除该声音对动作接续的等待，作者显式指定的事件时长仍生效。

Spine 事件可单独声明 `text`。显示时间由 `text_delay` 和 `text_duration` 控制，单位为毫秒。带 `choices` 时，`text` 用作对话标题，选项的 `text` 用作按钮文字。每个选项的 `next_mtn` 填写动作组或 `组名:事件名`，已有的 `group` 与 `motion` 分写方式也可读取。目标不存在的选项会跳过。`hide_text` 同时关闭当前对话，并取消已排定的对话。制作工具在原生动作事件的「对话选项」编辑并导出这些字段。[EX Studio 对话选项教程](https://live2d.pavostudio.com/doc/en-us/exstudio/spine-editor-tutorial/#application-of-dialogue-options)

Spine 动作事件的 `blend_mode` 为整数，`0` 表示覆盖，`1` 表示叠加，省略时使用覆盖。`blend_weight` 为 0–1，省略时使用 1。相同动画在同一轨道重新触发时，使用 `fade_in_loop` 指定淡入时长，单位为毫秒，默认 0。播放结束时，有同轨待机则回到待机，否则保留末帧，直到该轨道被替换或显式停止。LuvPetTool 将这些字段写入原生底包的动作事件。[EX Studio 动作事件手册](https://live2d.pavostudio.com/doc/en-us/exstudio/spine-editor/#motion-event-properties) · [Spine 多轨教程](https://live2d.pavostudio.com/doc/en-us/exstudio/spine-editor-tutorial/#simultaneous-playback-of-multiple-motion-groups)

`start_mtn 事件组` 调用当前 Spine 模型。`start_mtn 模型ID 事件组:事件名` 按原生 `options.id` 定位。Windows 可在同一场景已加载的 Spine 和 Cubism 槽位间转发该指令，跨槽链最多转发八次。目标未加载时跳过调用。Android 的单角色场景支持显式指定自身 ID。

## 制作工具历史兼容

以下章节记录旧资产转换约定。新包使用上文的 WPK／LPK 协议。

### 历史协议 v3

```text
角色.lpk
  1d862f7d02e6008f4550188a31ca654f      ViewerEX 的 config.mlve 索引
  001__常服.model3.json
  assets/                             网格、贴图、物理、姿势及待机
  LovePetControl/
    manifest.json                     协议标识、version 3、文件 SHA-256
    catalog.json                      衣装、动作、表情、语音、字幕和触控区
    assets/                           底包没有的控制素材，可省略
```

- 底包采用普通 `STD2_0` LPK 布局。衣装索引列出同一角色的模型入口。模型可从根目录解析自己的全部资源，包括待机动作。模型和工作台共享同一素材时，工作台引用根目录的那一份。
- 历史 v3 清单使用 `LovePetControl/manifest.json` 记录控制素材的文件和哈希。制作工具据此核验旧包。
- 使用制作工具的「导出通用底包」，或从归档中整目录移除 `LovePetControl/`，即可保留模型和衣装入口。底包可在 LuvPet 作为普通模型导入。ViewerEX 可从 LPK 入口导入，或解压 ZIP 后选择模型 JSON。
- LuvPetTool 仍可读取历史 v1、v2 包，其历史转换流程生成 v3 包。v2 使用同一套控制布局，并在 `LovePetControl/runtime/` 中附带运行库。
### 历史 WPK 布局

```text
角色.wpk
  <数字物品编号>/
    preview.png
    <数字物品编号>.lpk               标准 STD2_0 模型包
    config.json
    LovePetControl/
      manifest.json
      catalog.json
      assets/
```

历史 WPK 按封面、LPK、`config.json` 的顺序写入原生成员。文件校验规则取决于历史清单的版本。迁移时可保留原生成员并重新生成当前 v4 作者扩展。

[ViewerEX LPK 生成器](https://live2d.pavostudio.com/doc/zh-cn/exstudio/lpk-generator/) · [ViewerEX 创意工坊导出](https://live2d.pavostudio.com/doc/en-us/exstudio/workshop-uploader/)

### 准备历史转换素材目录

素材整理完成后，将整个目录交给制作工具，也可将它压为一个素材 ZIP 后交给工具转换。文件名和目录都是确定的输入。素材整理阶段可以人工处理，也可以用 AI 协助标注。Windows 工具按规则识别和校验，不需要网络或 AI。

```text
MyRole/
  role.json
  renames.json                         可选
  001__常服.model3.json
  002__舞台服.model3.json
  assets/
    models/anon.moc3
    textures/anon_00.png
    physics/anon.physics3.json
    idle/anon_idle.motion3.json
    motions/001/010__点头__body-left.motion3.json
    motions/002/010__拨弦__body.motion3.json
    expressions/001/020__微笑.exp3.json
    voices/001__演出前的问候.wav
    voices/001__演出前的问候.txt
```

- `role.json` 提供稳定 `id`、显示 `name`、来源 `game` 和分组 `group`。`id` 为 1–80 位 ASCII 字母、数字、下划线或短横线。换名字时保留原 ID。
- 衣装文件位于根目录，按 `三位编号__显示名.model3.json` 命名。Cubism 2 使用 `.model.json`。模型文件中的网格、贴图、物理、姿势和待机引用以素材目录为起点，实际资源放在 `assets/`。
- 动作放在 `assets/motions/<衣装三位编号>/`。文件名为 `三位编号__显示名[__触发区域].motion3.json`，Cubism 2 使用 `.mtn`。区域可用 `body`、`left`、`right`，多选用 `-` 连接。省略区域时，该动作可从列表播放。命名 `010__点头__body-left.motion3.json` 会生成一条「点头」，可由上身和左臂触发。
- 表情放在 `assets/expressions/<衣装三位编号>/`，按 `三位编号__显示名.exp3.json` 命名。Cubism 2 使用 `.exp.json`。
- 语音放在 `assets/voices/`，按 `三位编号__显示名.wav` 等规则命名。支持 WAV、MP3、OGG、M4A、FLAC。每条配同名 UTF-8 `.txt`，内容作为字幕。`.txt` 会写入目录索引。
- 网格使用 `.moc3` 或 `.moc`，贴图支持 PNG、JPG、JPEG、WebP。物理和姿势使用 JSON。制作 v3 包无需准备运行库文件。
- 每个列表的编号和展示名需唯一。为不同动作写实际差异，例如「向角色左侧拨弦」和「向角色右侧拨弦」。同一动作有多个触发区时，在同一个文件名里声明区域。用于资源定位的编号可以放在文件名前缀或索引 `id` 中。
- 如果素材整理时移动或改名，可直接更新模型 JSON，或附 UTF-8 的 `renames.json`，记录旧相对路径到新 `assets/` 路径的映射。挂接依赖原文件引用，工具会核对换名后每个引用能找到实际文件。

`role.json` 示例

```json
{
  "id": "example-role",
  "name": "示例角色",
  "game": "OurNotes",
  "group": "示例乐队",
  "hitRegions": {
    "001": {
      "body": [-0.4, -0.8, 0.4, -0.2],
      "expression": [-0.3, -0.2, 0.3, 0.2]
    }
  }
}
```

`hitRegions` 可省略。这里的坐标仅用于示范字段结构，实际制作填入模型自身坐标中的 `[xmin, ymin, xmax, ymax]`。合法区域名有 `body`、`left`、`right`、`expression`、`voice`、`wardrobe`、`menu`。Cubism 3 使用模型单位，以模型原点及 `PixelsPerUnit` 换算。Cubism 2 使用模型内部坐标。这些值与屏幕分辨率无关。

`renames.json` 示例

```json
{
  "textures/texture_00.png": "assets/textures/anon_00.png",
  "model.moc3": "assets/models/anon.moc3"
}
```

### 旧版 v1 与控制目录字段

| 文件 | 内容 |
| --- | --- |
| `manifest.json` | 根目录中的 UTF-8 JSON，包含 `format`、`version` 和 `files_sha256`。哈希表逐个列出清单本身以外的所有文件。 |
| `catalog.json` | 单角色目录。来源 `game`、`group`、角色 `id`、`name`、可选 `motionFadePolicy`，以及 `costumes`、`voices` 两个数组。 |
| `*.model.json` / `*.model3.json` | 每件衣装的 Live2D 模型配置。保留网格、贴图、可选物理及姿势、待机动作和声明式口型设置。 |
| `assets/` | 模型和目录实际引用的媒体资源。路径以 `/` 分隔，覆盖衣装资源以及动作、表情和语音。 |
| `runtime/` | v1 包内随附的旧版渲染内核。LuvPet 校验旧文件，并使用 APK 内置运行库渲染。 |

`catalog.json` 的字段

| 记录 | 字段 |
| --- | --- |
| 衣装 | `id`、`name`、`flag`、`file`、布尔值 `cubism3`、`actions`、`expressions`。可选 `hitRegions`。 |
| 动作 | `id`、`name`、`flag`、`file`、`categories`。时长 `duration` 为秒，`fadeIn` 和 `fadeOut` 为毫秒。有 `motionFadePolicy: "source"` 时应用来源淡入淡出。 |
| 表情 | `id`、`name`、`flag`、`file`。空 `file` 表示恢复默认表情。 |
| 语音 | `id`、`name`、`flag`、`file`、`caption`。可选 `costumeIds` 限定可用于演出的衣装。 |

各 `id` 都是非负 32 位整数，在所属数组内唯一。`flag` 用于收藏和演出，在所属数组内唯一，为 1–128 位 ASCII 字母、数字、下划线或短横线。迁移合并旧条目时，可用 `aliasFlags` 保留此前的标识。完全相同的衣装合并时，`aliasIds` 保留旧衣装编号。工作台使用 `name` 展示，切换语言或改显示名时保留 `id` 和 `flag`。

旧 v1 的 ZIP 将上述文件直接放在根目录。LPK 采用未加密 `STD2_0` 容器，在根目录额外放 `config.mlve`，并将其列入 `files_sha256`。WPK 在外层使用 `config.json` 声明内嵌 `.lpk` 的 `lpkFile`，角色和协议清单位于这份 LPK 内。制作工具的历史转换入口可校验并整理这些资产。

包文件和展开后的数据均不超过 2 GB，最多 20,000 个文件。单个模型或索引 JSON 不超过 12 MiB。路径使用相对路径，禁止重复路径、父目录引用、Windows 设备名和路径转义。包内文件名必须与清单一致。模型名称、字幕和素材一律按数据处理。桌面控制台、ViewerEX 控制脚本、安装器、网络前端和程序文件不属于协议内容。

### 历史转换边界

- 当前发布和交换使用 WPK、LPK。旧版 ZIP 转换属于工具的历史素材整理流程，适用格式见「历史协议 v3」及「旧版 v1 与控制目录字段」。
- 旧版发行 ZIP 依据旧索引整理为协议包。相同播放素材的重复入口保留触发区域和收藏别名。不同素材同名时使用可核实的触发区域、源文件标识或实际时长区分。
- 第三方 LPK、WPK 依据声明式模型、动作、表情及音频数据转换。源包含专有脚本、加密创意工坊配置或独立联动场景时，需要对应的源配置。第三方无文本的语音会明确标记缺少字幕。转换只使用能够读取的数据，缺失的显示描述、交互区域可从管理素材的原始文件补充。
