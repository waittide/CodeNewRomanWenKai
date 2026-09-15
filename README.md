# CodeNewRoman WenKai

[![Release](https://github.com/waittide/codenewroman-wenkai/actions/workflows/release.yml/badge.svg)](https://github.com/waittide/codenewroman-wenkai/actions/workflows/release.yml)
[![Build check](https://github.com/waittide/codenewroman-wenkai/actions/workflows/build.yml/badge.svg)](https://github.com/waittide/codenewroman-wenkai/actions/workflows/build.yml)
[![代码许可: MIT](https://img.shields.io/badge/%E4%BB%A3%E7%A0%81-MIT-blue.svg)](LICENSE)
[![字体许可: OFL--1.1](https://img.shields.io/badge/%E5%AD%97%E4%BD%93-OFL--1.1-orange.svg)](LICENSE-OFL.txt)

把 **Code New Roman**（Nerd Fonts 补丁版）、**LXGW 霞鹜文楷** 和 **Twemoji** 彩色 emoji
合并成一套终端字体：等宽网格严格对齐，图标、汉字、假名、谚文、彩色 emoji 全都在，
中文不再退化成系统后备字体。

```
~/code % 中文与 emoji 混排 🎉  汉字占 2 格、emoji 占 2 格、ASCII 占 1 格
```

## 特性

- **两族 8 个面**：
  - `CodeNewRoman WenKai Mono` —— 等宽族，拉丁缩到半格（1024/2048 em）
  - `CodeNewRoman WenKai` —— 比例族，拉丁保持原生比例宽度（Propo 源）
  - 每族含 Regular / Light / Bold / Italic
- **严格的 2:1 等宽网格**：拉丁步进 1024、汉字/emoji 步进 2048，fontconfig 因此判定为
  等宽双宽字体，终端里中英文能真正对齐。
- **CJK**：汉字 + 假名 + 谚文 + 注音 + 标点，按优先级裁剪到固定字形预算内
  （默认 38500，`--budget` 可调）。
- **彩色 emoji**：Twemoji COLRv0 矢量彩色（不是 CBDT 位图，可与轮廓字体混排），
  键帽 / ZWJ / 旗帜等序列靠 GSUB 连字还原。
- **Nerd Fonts 3.4.0 图标**：直接用上游已打补丁的 CodeNewRoman Mono/Propo 源，
  本项目不重复打补丁。
- **自绘半圆端头** `◖` U+25D6 / `◗` U+25D7：按“直径 = 行高”画，Yazi 之类 TUI 的
  圆角端头终于和整行高亮背景等高（上游两套源字体都没有这两个字形）。
- **Light 面**用几何内缩（沿轮廓法线向内收缩）生成；**Italic 的 CJK** 用 0.2 shear
  机械倾斜，不额外增大体积。
- **构建可复现（输入与工具链锁定）**：上游字体版本 + SHA-256、fontTools 版本、
  `head` 时间戳全部写死；同一环境下重复构建逐字节一致，细节见
  [复现性与校验](#复现性与校验)。

## 下载安装

到 [Releases](https://github.com/waittide/codenewroman-wenkai/releases) 下载：

- 8 个 `.ttf`（两族 × 4 面），或
- `CodeNewRomanWenKai-<版本>.zip`（字体 + `LICENSE-OFL.txt` + `ATTRIBUTION.md`），
- `SHA256SUMS.txt` 可用来校验下载完整性。

```bash
# 以 Linux 为例
mkdir -p ~/.local/share/fonts/CodeNewRomanWenKai
cp CodeNewRomanWenKai*.ttf ~/.local/share/fonts/CodeNewRomanWenKai/
fc-cache -f ~/.local/share/fonts/CodeNewRomanWenKai
fc-list | grep -i 'CodeNewRoman WenKai'     # 确认装上了
```

终端里把字体族设成 `CodeNewRoman WenKai Mono`（等宽场景）或
`CodeNewRoman WenKai`（正文比例宽度）。`Regular / Light / Bold / Italic` 四个面会由
系统按字重自动选。

## 从源码构建

依赖：`python3`(≥3.9)、`bash`、`curl`、`tar`(需支持 xz)、`sha256sum`。

```bash
git clone https://github.com/waittide/codenewroman-wenkai.git
cd codenewroman-wenkai
./build.sh --install          # 构建并安装到 ~/.local/share/fonts/CodeNewRomanWenKai
```

首次运行会自动完成：建 `.venv` 装 fontTools（版本见 `requirements.txt`）→
把上游源字体下载到 `src/` 并逐个校验 SHA-256 → 生成中间产物 `parts/` →
合并 8 个面 → 用 `check_font.py` 自检每个面 → 输出到 `dist/`。

### `build.sh` 常用参数

| 参数 | 说明 |
| --- | --- |
| `-o, --out DIR` | 输出目录（默认 `dist/`） |
| `--styles LIST` | 只构建这些面，如 `--styles Regular,Bold` |
| `--families LIST` | 只构建这些族：`mono` / `propo` |
| `--budget N` | CJK 字形预算（默认 38500，越大覆盖越全、体积越大） |
| `--version V` | 写入字体的版本号（默认取最近的 git tag） |
| `--install` | 构建后安装到 `--install-dir` 并刷新 fontconfig |
| `--skip-parts` | 复用已有 `parts/`，不重新生成中间产物 |
| `--extra-emoji` | 额外生成 Noto 彩色 emoji 变体（需先 `./fetch-sources.sh --extra`） |
| `--no-zip` / `--no-check` | 不打包 zip / 跳过产物自检 |

### 单独跑某一阶段

```bash
./fetch-sources.sh                 # 只要源字体（--check 只校验不下载）
build_font.py parts  --partdir parts --sources src
build_font.py merge  --partdir parts --latin mono --style Light \
    --family "CodeNewRoman WenKai Mono" --out dist/x.ttf
./check_font.py dist/x.ttf --family "CodeNewRoman WenKai Mono" --style Light --latin mono
```

## 目录结构

```
build.sh             一键构建入口（依赖安装 + 源字体 + parts + 合并 + 自检 + 打包）
build_font.py        核心：CFF->TrueType 转曲、缩放、细体化、合并、cmap/COLR/GSUB 处理
check_font.py        产物自检（本地构建与 CI 都跑）
fetch-sources.sh     下载并逐文件校验上游源字体（版本 + SHA-256 锚点唯一处）
requirements.txt     构建依赖（固定的 fontTools 版本）
src/                 上游源字体        （gitignore，按需下载）
parts/               中间产物          （gitignore）
dist/                构建产物          （gitignore）
.github/workflows/   CI：Release 发布 / 冒烟构建
```

## 构建流程

1. `parts`：拉丁 CFF→TrueType 转曲（Mono 族额外缩到 1024/2048 半格网格）、
   文楷缩放到 upem 2048 并加 `wk.` 前缀、emoji 归一宽度到 2 格并加 `em.` 前缀。
2. `merge`：按优先级把 CJK 字形选进预算内，拉丁面保持原 gid 顺序（这样它的
   GSUB/GPOS 仍然有效），拼上 emoji 与自绘端头，重建 cmap（format 4/12/14）、
   COLR/CPAL、GSUB 的 emoji 连字，最后写 name/OS-2/head/maxp/post。
3. `check_font.py`：把上面这些不变量验一遍（见下）。

## 产物规格

| 项 | 值 |
| --- | --- |
| 族名 / 面 | `CodeNewRoman WenKai`、`CodeNewRoman WenKai Mono` × Regular/Light/Bold/Italic |
| unitsPerEm | 2048 |
| 步进（Mono 族） | 拉丁 1024（半格）、CJK/emoji 2048（两格）；fontconfig `spacing=Dual` |
| 步进（Propo 族） | CJK/emoji 2048，拉丁保持原生比例宽度；fontconfig `spacing=Proportional` |
| 字形数 / cmap 码位 | 65477 字形 / 52615 码位 |
| 彩色表 | COLR v0 + CPAL（1063 项调色板，3689 个基字形） |
| emoji 连字 | GSUB 2470 条（键帽 / ZWJ / 旗帜序列） |
| 单面体积 | ≈26 MB（Light 与斜体略大；`--budget` 决定中文部分的占比） |
| 组成版本 | CodeNewRoman NF Mono/Propo 2.00（Nerd Fonts 3.4.0）+ LXGW WenKai Mono 1.522 + Twemoji 0.7.0 |

CJK 覆盖（默认预算 38500，实测一个面）：

| 区段 | 覆盖 |
| --- | --- |
| 基本汉字 U+4E00–9FFF | 20992 / 20992（全） |
| 谚文 U+AC00–D7A3 | 11172 / 11172（全） |
| 扩展 A U+3400–4DBF | 5001 / 6592 |
| 假名 / 注音 / CJK 标点 / 部首 | 205/208、43/48、60/64、115/128 |
| 兼容汉字 / 全角 / 带圈括号 | 368/512、225/240、255/256 |
| 扩展 B 及以后 | 16 / 65536 |
| Nerd Fonts 图标（PUA） | 3509 码位 |
| emoji（U+1F000 以上） | 8144 码位 |

## 自检项目

`check_font.py` 会在每次构建后运行（CI 也一样），断言的都是“字体坏了就会出现”的东西：

- 是 TrueType（`glyf`）而非遗留 CFF，upem = 2048，`post` 格式 2（COLR/GSUB 靠字形名引用）
- `head.created/modified` 等于常量 `SOURCE_DATE`（可复现）
- cmap 覆盖 ASCII / Nerd Fonts 图标(PUA) / 汉字 / 假名 / 注音 / 谚文 / emoji / 自绘圆头
- 等宽族 2:1 网格：拉丁 1024、汉字与 emoji 2048、圆头 1024
- `◖`/`◗` 高度 = 行高（`ascent - descent + lineGap`），外缘分别贴左/右格边
- `COLR` + `CPAL` 齐全、emoji 基字形在 COLR 里、GSUB 连字数量正常
- 字形前缀 `wk.` / `em.` 存在（说明三套字形成功隔离、表引用没错位）
- `name` 表族名/字重/PostScript 名与构建参数一致，且保留上游版权与 OFL 声明
- `OS/2` PANOSE 比例值（Mono 9 / Propo 2）

## 复现性与校验

- **输入锁定**：上游字体只认 `fetch-sources.sh` 里的版本 + SHA-256（逐个文件校验）；
  构建依赖固定在 `requirements.txt`；`head.created` / `head.modified` 写死为常量
  `SOURCE_DATE`。
- 同一环境下重复执行 `./build.sh`，产物逐字节一致（连跑多次哈希相同）。
  把同一份代码 clone 到别的目录重建，产物体积与语义一致，但哈希可能不同（见下一条）。
- **跨环境不要假设哈希相同**：fontTools 打包 COLR/GSUB 时用子表对象的地址
  （`otBase._gatherTables` 里的 `id()` 已访问表）做去重记录，地址复用会让相同输入
  产出体积、语义完全相同、字节布局不同的表（实测 25 次构建里出现过 1 次）。
  所以发布产物的权威校验值是 Release 附件里的 `SHA256SUMS.txt`，而不是某个
  “应当恒定”的哈希。
- 比哈希更硬的保证是 `check_font.py`：每次构建都会跑，断言的是字体能不能用
  （等宽网格、码位覆盖、彩色表、连字、命名、圆头几何），而不是字节长什么样。

## 已知限制

- **CJK 是按预算裁剪的**：默认 38500 字形下，基本汉字与谚文全都在，扩展 A 覆盖
  5001/6592，扩展 B 及以后只剩 16 个码位（生僻字、古籍用字基本没有）。
  用 `--budget` 放宽会线性增大体积。
- **emoji 只到 Twemoji 0.7.0 的覆盖面**，且是 COLRv0（无渐变等 v1 特性）；
  新版本 emoji 缺失时终端会显示豆腐块或后备字体。
- **无 hinting**：轮廓只做数字化，不做指令级微调，清晰度取决于系统 rasterizer
  与终端（现代 Linux/macOS 渲染无碍）。
- **构建脚本在 Linux 上验证**；产物是标准 TTF，可在任何平台使用，但 Windows 未实测。

## 许可

| 对象 | 许可 |
| --- | --- |
| 本仓库脚本与文档（`build_font.py`、`build.sh`、`check_font.py`、`fetch-sources.sh` 等） | MIT，见 [LICENSE](LICENSE) |
| 构建出的字体 | **SIL OFL 1.1**，见 [LICENSE-OFL.txt](LICENSE-OFL.txt) |
| Twemoji 图形 | CC-BY 4.0（署名已写入字体的 `name` 表与 `LICENSE-OFL.txt`） |

生成字体是上游字体的演绎作品，**必须继续以 OFL 1.1 分发字体本体**（OFL 不允许换许可）。
族名不含上游保留字体名，逐项核对见 [ATTRIBUTION.md](ATTRIBUTION.md)。

## 上游与致谢

- [Code New Roman](https://github.com/ryanoasis/nerd-fonts/tree/master/src/unpatched-fonts/CodeNewRoman) © 2014 Sam Radian
- [Nerd Fonts](https://github.com/ryanoasis/nerd-fonts)（图标补丁）
- [LXGW WenKai / 霞鹜文楷](https://github.com/lxgw/LxgwWenKai) © 2021-2026 LXGW
- [Klee](https://github.com/fontworks-fonts/Klee) © 2020 The Klee Project Authors
- [Twemoji](https://github.com/twitter/twemoji) / [twemoji-colr](https://github.com/mozilla/twemoji-colr)
- [Noto Color Emoji](https://github.com/googlefonts/noto-emoji)（实验分支）

## English

`codenewroman-wenkai` builds **CodeNewRoman WenKai** / **CodeNewRoman WenKai Mono**:
a terminal font that merges Nerd Fonts-patched *Code New Roman* (Latin + icons),
*LXGW WenKai* (CJK), and *Twemoji* color emoji into two 4-face families, with a strict
2:1 monospace grid (Latin 1024 / CJK & emoji 2048 units per em).

Prebuilt fonts are attached to each [release](https://github.com/waittide/codenewroman-wenkai/releases);
`./build.sh` rebuilds them from pinned upstream sources (versions + SHA-256 in
`fetch-sources.sh`) and runs `check_font.py` on every output. Generated fonts are
Modified Versions licensed under the SIL OFL 1.1; build scripts are MIT.
