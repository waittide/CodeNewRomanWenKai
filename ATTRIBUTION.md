# 上游来源与许可 / Upstream sources and licensing

本仓库只包含构建脚本，不包含任何字形数据。`./fetch-sources.sh` 按固定版本与
SHA-256 下载下列上游字体到 `src/original/` 的四个子目录，`./build.sh` 把它们合并成
**CodeNewRoman WenKai** / **CodeNewRoman WenKai Mono** 两族各 6 个面。

| 构件 | 上游版本 | `src/original/` 中的文件 | 许可 |
| --- | --- | --- | --- |
| 拉丁字形 + Nerd Fonts 图标（等宽族源） | Nerd Fonts **v3.4.0**（CodeNewRoman **Mono**） | `codenewroman_mono/CodeNewRomanNerdFontMono-{Regular,Bold,Italic}.otf` | SIL OFL 1.1（原始 Code New Roman © 2014 Sam Radian）+ 图标补丁 MIT |
| 拉丁字形 + Nerd Fonts 图标（比例族源） | Nerd Fonts **v3.4.0**（CodeNewRoman **Propo**） | `codenewroman/CodeNewRomanNerdFontPropo-{Regular,Bold,Italic}.otf` | 同上 |
| 汉字/假名/谚文/注音（等宽族源） | LXGW WenKai **Mono** v1.522 | `lxgw_mono/LXGWWenKaiMono-{Light,Regular,Medium}.ttf` | SIL OFL 1.1（© 2021-2026 LXGW，含 © 2020 The Klee Project Authors） |
| 汉字/假名/谚文/注音（比例族源） | LXGW WenKai v1.522 | `lxgw/LXGWWenKai-{Light,Regular,Medium}.ttf` | 同上 |

不引入任何 emoji 字体：彩色 emoji 交给系统 emoji 字体 fallback（理由见
`README.md` 的「已知限制」）。

上游各文件的 SHA-256 锚点只有一处定义：`fetch-sources.sh`。改动上游版本时，
只在那个文件里改 URL 与哈希，脚本会逐个校验。

链接:

- Nerd Fonts: <https://github.com/ryanoasis/nerd-fonts>（Code New Roman 原始字体见
  `src/unpatched-fonts/CodeNewRoman`）
- LXGW WenKai: <https://github.com/lxgw/LxgwWenKai>
- Klee: <https://github.com/fontworks-fonts/Klee>

## 生成面的来源

上游没有提供全部 6 个面，缺的部分由脚本算法生成，来源可追溯：

| 生成面 | 拉丁来源 | CJK 来源 |
| --- | --- | --- |
| Light | Regular 内缩 17 单位 | 上游 **Light** 原样 |
| Regular | 上游 **Regular** 原样 | 上游 **Regular** 原样 |
| Bold | 上游 **Bold** 原样 | 上游 **Medium** 外扩 35 单位 |
| LightItalic | 上游 **Italic** 内缩 17 单位 + 拉丁自带倾斜 | 上游 **Light** + CJK shear 0.2 |
| Italic | 上游 **Italic** 原样 | 上游 **Regular** + CJK shear 0.2 |
| BoldItalic | 上游 **Italic** 外扩 35 单位 | 上游 **Medium** 外扩 35 单位 + CJK shear 0.2 |

即：**没有引入第五个上游来源**，所有面都由上述四组上游文件的轮廓变换得到。

## 保留字体名（Reserved Font Name, RFN）

OFL 1.1 要求：演绎版本不得使用上游声明的保留字体名。逐项核对如下。

- **Code New Roman**：上游许可文本（Nerd Fonts 的 `license.txt`）只声明
  “licensed under the SIL Open Font License, Version 1.1”，**未声明保留字体名**。
- **LXGW WenKai**：OFL 声明的保留字体名为 `'霞鹜'`、`'霞鶩'`、`'落霞孤鹜'`、
  `'落霞孤鶩'`、`'LXGW'`。本项目的族名 `CodeNewRoman WenKai` /
  `CodeNewRoman WenKai Mono` **不含上述任何一个**，因此符合 OFL 对 Modified
  Version 的命名要求。（注意 `WenKai`/`文楷` 本身不是保留字体名，可以用。）
- **Klee**：本项目使用的文楷已内嵌 Klee 部分字形，其 OFL 覆盖在文楷的许可文本里，
  同样未对 `CodeNewRoman WenKai` 这个族名构成冲突。

生成字体的 `name` 表保留了全部上游版权声明（nameID 0 / 7 / 13 / 14），并且
**必须继续以 OFL 1.1 分发字体本体**——OFL 不允许把字体换成别的许可。本仓库的
脚本与文档另用 MIT（见 `LICENSE`）。

## 复现性

- 上游字体：版本 + SHA-256 固定（`fetch-sources.sh`），逐文件校验。
- 构建依赖：`fonttools==4.65.0`（`requirements.txt`），不同版本可能产生不同字节。
- 时间戳：`build_font.py` 把 `head.created` / `head.modified` 固定为常量
  `SOURCE_DATE`。
- 上述锁定下，同一环境重复构建的产物逐字节一致（已实测多次）。
- 局限：fontTools 打包 GSUB 等 OT 表时用子表对象的地址（`otBase.py`
  `_gatherTables` 里的 `id()` 已访问表）记录去重，地址复用会让相同输入产出体积、
  语义相同、字节布局不同的表。因此跨环境（不同目录、不同 Python 版本）不保证
  哈希一致 —— 发布产物的权威校验值是 Release 附件里的 `SHA256SUMS.txt`。
