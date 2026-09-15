# 上游来源与许可 / Upstream sources and licensing

本仓库只包含构建脚本，不包含任何字形数据。`./fetch-sources.sh` 按固定版本与
SHA-256 下载下列上游字体到 `src/`，`./build.sh` 把它们合并成
**CodeNewRoman WenKai** / **CodeNewRoman WenKai Mono**。

| 构件 | 上游版本 | `src/` 中的文件 | 许可 |
| --- | --- | --- | --- |
| 拉丁字形 + Nerd Fonts 图标 | Nerd Fonts **v3.4.0**（CodeNewRoman Mono/Propo） | `CodeNewRomanNerdFont{Mono,Propo}-{Regular,Bold,Italic}.otf` | SIL OFL 1.1（原始 Code New Roman © 2014 Sam Radian）+ 图标补丁 MIT |
| 汉字/假名/谚文/注音 | LXGW WenKai Mono **v1.522** | `LXGWWenKaiMono-{Regular,Light,Medium}.ttf` | SIL OFL 1.1（© 2021-2026 LXGW，含 © 2020 The Klee Project Authors） |
| 彩色 emoji（默认） | Twemoji Mozilla **v0.7.0**（COLRv0） | `twemoji.ttf` | 图形 CC-BY 4.0；字体代码 MIT |
| 彩色 emoji（实验，`--extra-emoji`） | Noto Color Emoji（上游主干，COLRv1 与 CBDT 两份） | `noto-colrv1.ttf`、`NotoColorEmoji.ttf` | SIL OFL 1.1（© 2022 Google Inc.） |

链接:

- Nerd Fonts: <https://github.com/ryanoasis/nerd-fonts>（Code New Roman 原始字体见 `src/unpatched-fonts/CodeNewRoman`）
- LXGW WenKai: <https://github.com/lxgw/LxgwWenKai>
- Klee: <https://github.com/fontworks-fonts/Klee>
- Twemoji: <https://github.com/mozilla/twemoji-colr>（图形来自 <https://github.com/twitter/twemoji>）
- Noto Color Emoji: <https://github.com/googlefonts/noto-emoji>

上游各文件的 SHA-256 锚点只有一处定义：`fetch-sources.sh`。改动上游版本时，
只在那个文件里改 URL 与哈希，脚本会逐个校验。

## 保留字体名（Reserved Font Name, RFN）

OFL 1.1 要求：演绎版本不得使用上游声明的保留字体名。逐项核对如下。

- **Code New Roman**：上游许可文本（`src/unpatched-fonts/CodeNewRoman/license.txt`）
  只声明 “licensed under the SIL Open Font License, Version 1.1”，
  **未声明保留字体名**。
- **LXGW WenKai**：OFL 声明的保留字体名为 `'霞鹜'`、`'霞鶩'`、`'落霞孤鹜'`、
  `'落霞孤鶩'`、`'LXGW'`。本项目的族名 `CodeNewRoman WenKai` /
  `CodeNewRoman WenKai Mono` **不含上述任何一个**，因此符合 OFL 对 Modified
  Version 的命名要求。（注意 `WenKai`/`文楷` 本身不是保留字体名，可以用。）
- **Klee / Noto / Twemoji**：Klee 与 Noto 的 OFL 未在本项目使用的部分声明 RFN；
  Twemoji 图形走 CC-BY 4.0，只需要署名（已写入生成字体的 `name` 表与
  `LICENSE-OFL.txt`）。

生成字体的 `name` 表保留了全部上游版权声明（nameID 0 / 7 / 13 / 14），并且
**必须继续以 OFL 1.1 分发字体本体**——OFL 不允许把字体换成别的许可。本仓库的
脚本与文档另用 MIT（见 `LICENSE`）。

## 复现性

- 上游字体：版本 + SHA-256 固定（`fetch-sources.sh`）。
- 构建依赖：`fonttools==4.65.0`（`requirements.txt`），不同版本可能产生不同字节。
- 时间戳：`build_font.py` 把 `head.created` / `head.modified` 固定为常量
  `SOURCE_DATE`。
- 上述锁定下，同一环境重复构建的产物逐字节一致（已实测多次）。
- 局限：fontTools 打包 COLR/GSUB 时用子表对象的地址（`otBase.py`
  `_gatherTables` 里的 `id()` 已访问表）记录去重，地址复用会让相同输入产出体积、
  语义相同、字节布局不同的表。因此跨环境（不同目录、不同 Python 版本）不保证
  哈希一致 —— 发布产物的权威校验值是 Release 附件里的 `SHA256SUMS.txt`。
