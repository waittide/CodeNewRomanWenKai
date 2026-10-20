# CodeNewRoman WenKai

[![Release](https://github.com/waittide/CodeNewRomanWenKai/actions/workflows/release.yml/badge.svg)](https://github.com/waittide/CodeNewRomanWenKai/actions/workflows/release.yml)
[![Build check](https://github.com/waittide/CodeNewRomanWenKai/actions/workflows/build.yml/badge.svg)](https://github.com/waittide/CodeNewRomanWenKai/actions/workflows/build.yml)
[![代码许可: MIT](https://img.shields.io/badge/%E4%BB%A3%E7%A0%81-MIT-blue.svg)](LICENSE)
[![字体许可: OFL--1.1](https://img.shields.io/badge/%E5%AD%97%E4%BD%93-OFL--1.1-orange.svg)](LICENSE-OFL.txt)

把 **Code New Roman**（Nerd Fonts 补丁版）和 **LXGW 霞鹜文楷** 合并成一套终端字体：
等宽网格严格对齐，图标、汉字、假名、谚文、注音全都在，中文不再退化成系统后备字体。

```
~/code % 中文混排 汉字占 2 格、ASCII 占 1 格
```

不含 emoji：彩色 emoji 跨平台渲染差异太大（COLRv0 / COLRv1 / CBDT / SVG-in-OT 各有
失效平台），而且会吃满 `maxp.numGlyphs` 的 65535 上限、把 CJK 挤掉一半。
emoji 交给系统 emoji 字体 fallback，风格跟系统一致。

## 特性

- **两族 12 个面**（族 × 字重 × 直立/倾斜）：
  - `CodeNewRoman WenKai Mono` —— 等宽族，拉丁缩到半格（1024/2048 em）
  - `CodeNewRoman WenKai` —— 比例族，拉丁保持原生比例宽度（Propo 源）
  - 每族含 Light / Regular / Bold / LightItalic / Italic / BoldItalic
- **严格的 2:1 等宽网格**（Mono 族）：拉丁步进 1024、汉字步进 2048，fontconfig 因此判定为
  等宽双宽字体，终端里中英文能真正对齐。比例族则保留拉丁原生宽度。
- **CJK**：汉字 + 假名 + 谚文 + 注音 + 标点 + 扩展 A/B，按优先级裁剪到固定字形预算内
  （默认 52000，实测可全收 42375 个 CJK 字形）。
- **Nerd Fonts 3.4.0 图标**：直接用上游已打补丁的 CodeNewRoman Mono/Propo 源，
  本项目不重复打补丁。
- **自绘半圆端头** `◖` U+25D6 / `◗` U+25D7：按“直径 = 行高”画，Yazi 之类 TUI 的
  圆角端头终于和整行高亮背景等高（上游两套源字体都没有这两个字形）。
- **算法补面**：上游只给了 Latin 的 Regular/Bold/Italic 和 CJK 的 Light/Regular/Medium，
  其余面全部由 `adjust_weight`（斜接位移，等价于描边外扩）和 `shear_glyf`（倾斜）生成，
  并不引入额外的上游字体，详见[字重与倾斜怎么来的](#字重与倾斜怎么来的)。
- **构建可复现（输入与工具链锁定）**：上游字体版本 + SHA-256、fontTools 版本、
  `head` 时间戳全部写死；同一环境下重复构建逐字节一致，细节见
  [复现性与校验](#复现性与校验)。

## 下载安装

到 [Releases](https://github.com/waittide/CodeNewRomanWenKai/releases) 下载：

- 12 个 `.ttf`（两族 × 6 面），或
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
`CodeNewRoman WenKai`（正文比例宽度）。六个面由系统按字重/倾斜自动选。

## 从源码构建

依赖：`python3`(≥3.9)、`bash`、`curl`、`tar`(需支持 xz)、`sha256sum`。

```bash
git clone https://github.com/waittide/CodeNewRomanWenKai.git
cd CodeNewRomanWenKai
./build.sh --install          # 构建并安装到 ~/.local/share/fonts/CodeNewRomanWenKai
```

首次运行会自动完成：建 `.venv` 装 fontTools（版本见 `requirements.txt`）→
把上游源字体下载到 `src/original/` 并逐个校验 SHA-256 → 生成 24 个中间产物到
`src/middle/` → 合并 12 个面到 `src/final/` → 用 `check_font.py` 自检每个面。

### `build.sh` 常用参数

| 参数 | 说明 |
| --- | --- |
| `-o, --out DIR` | 输出目录（默认 `src/final/`） |
| `--styles LIST` | 只构建这些面，如 `--styles Regular,Bold`（默认六个面全建） |
| `--families LIST` | 只构建这些族：`mono` / `propo` |
| `--budget N` | CJK 字形预算（默认 52000，已足够全收；调小会丢扩展 A/B 等生僻字） |
| `--version V` | 写入字体的版本号（默认取最近的 git tag） |
| `--install` | 构建后安装到 `--install-dir` 并刷新 fontconfig |
| `--skip-original` | 跳过源字体校验/下载（`src/original/` 已就绪时用） |
| `--skip-middle` | 复用已有 `src/middle/`，不重新生成中间产物 |
| `--no-zip` / `--no-check` | 不打包 zip / 跳过产物自检 |

### 单独跑某一阶段

```bash
./fetch-sources.sh                 # 只要源字体（--check 只校验不下载）
.venv/bin/python build_font.py middle --origdir src/original --middledir src/middle
.venv/bin/python build_font.py merge --middledir src/middle --latin mono --style Light \
    --family "CodeNewRoman WenKai Mono" --out src/final/x.ttf
.venv/bin/python check_font.py src/final/x.ttf --family "CodeNewRoman WenKai Mono" \
    --style Light --latin mono --version 1.0.0
```

`middle` 阶段约 6 分钟（24 个面都要重算轮廓），`merge` 每面约 14 秒。

## 三层目录

```
src/original/          原始下载，逐文件校验 SHA-256（gitignore）
  codenewroman/          CodeNewRomanNerdFontPropo-{Regular,Bold,Italic}.otf
  codenewroman_mono/     CodeNewRomanNerdFontMono-{Regular,Bold,Italic}.otf
  lxgw/                  LXGWWenKai-{Light,Regular,Medium}.ttf
  lxgw_mono/             LXGWWenKaiMono-{Light,Regular,Medium}.ttf
src/middle/            中间产物：4 源 × 6 面 = 24 个（gitignore）
  codenewroman/          CodeNewRoman-{Light,Regular,Bold,LightItalic,Italic,BoldItalic}.ttf
  codenewroman_mono/     CodeNewRomanMono-{同上}.ttf
  lxgw/                  LXGWWenKai-{同上}.ttf
  lxgw_mono/             LXGWWenKaiMono-{同上}.ttf
src/final/             最终字体：2 族 × 6 面 = 12 个（gitignore）
  CodeNewRomanWenKai{,Mono}-{Light,Regular,Bold,LightItalic,Italic,BoldItalic}.ttf
```

中间产物两层各自带自己的 `name` 表（版本号 `0.6`）与 `OS/2` 字重位，可以单独拿去
用或对比；`final` 才是合并产物。

## 构建流程

1. **`middle`**：拉丁 OTF 走 CFF→TrueType 转曲（`_prep_tt`），Mono 族把整面等比压到
   1024/1126（宽高同缩 0.909，保留源字体的宽高比）；文楷缩放到 upem 2048、删掉
   GPOS/GSUB/GDEF/vhea/vmtx/gasp/prep/FFTM（合并后这些表的引用会失效），字形加 `wk.`
   前缀。然后按 `STYLE_SPEC` 补出六个面：
   - 缺的字重用 `adjust_weight(font, ±N)` 生成（斜接位移：每条边精确外移 N，
     所以笔画增厚恒为 2N，细笔粗笔一视同仁）
   - 倾斜面里拉丁用上游真 Italic 面（不是斜切：上游 Italic 的 `l`/`a`/`g` 是重绘的），
     CJK 用 `shear_glyf(font, 0.2)` 机械倾斜
2. **`merge`**：载入对应面的拉丁 + CJK 中间产物 → 按 `CJK_PRIORITY` 把 CJK 字形选进
   预算内 → 拼接 glyphOrder（拉丁在前，保持原 gid，GSUB/GPOS 因此仍有效）→ 拼上自绘
   端头 → 重建 cmap（format 4/12，并筛选 CJK 源的 format 14 UVS，避免引用已裁掉的字形）
   → 写 name/OS-2/head/maxp/post。
3. **`check_font.py`**：把上面这些不变量验一遍（见下）。

## 字重与倾斜怎么来的

上游素材的覆盖面是不完整的，这是本项目存在的根本原因：

| | 上游实际提供 | 本项目生成 |
| --- | --- | --- |
| Code New Roman | Regular(400) / Bold(700) / Italic(400) | + Light(300)、LightItalic、BoldItalic |
| LXGW WenKai | Light(300) / Regular(400) / Medium(500) | + Bold(700)、三个倾斜面 |

`middle` 的六面配方（`build_font.py` 的 `STYLE_SPEC`）：

| 面 | 拉丁源 | 拉丁处理 | CJK 源 | CJK 处理 |
| --- | --- | --- | --- | --- |
| Light | Regular | 内缩 17 | Light | 原样 |
| Regular | Regular | 原样 | Regular | 原样 |
| Bold | Bold | 原样 | Medium | 外扩 19 |
| LightItalic | Italic | 内缩 17 | Light | shear 0.2 |
| Italic | Italic | 原样 | Regular | shear 0.2 |
| BoldItalic | Italic | 外扩 35 | Medium | 外扩 19 + shear 0.2 |

### 改重算法

`adjust_weight()` 走**斜接位移**（miter offset），不是逐点推法线：

- 每个点取「进入线段」与「离开线段」各自的真实法线，位移方向是两者的角平分线，
  位移量乘 `1/cos(半角)`。结果是**每条直线边都精确外移 `strength`**，因此笔画增厚
  恒为 `2·strength`——细笔和粗笔增量一样，不会把字内的粗细对比放大。
- 直角拐点的位移是 `strength·√2`，但两个轴的投影各为 `strength`，边的位置依旧准。
- 180° 回折（发丝尖）的法线互相抵消，该点不动，免得拉出长刺；斜接比超过 `MITER_LIMIT = 4`
  按上限截断（等价 bevel）。
- 洞（内轮廓）靠「主导绕向」识别后反向移动，不会把洞填死。
- 不做布尔合并：TrueType 的非零环绕规则会自动吃掉外扩产生的自交。

这是 FontForge `lj_miter` 描边外扩的数学。但**不用** FontForge 的 `changeWeight`——
它的 `SplineSetRemoveOverlap` 在这些二次曲线 CJK 轮廓上会报
`Internal Error (overlap): Winding number did not return to 0` 并直接产坏字形（实测
`十` 量出 596.9、`永` 量出 5.0）；也不用 FreeType 的 `FT_Outline_Embolden`，它的方向启发式
在同一轮廓里会让部分顶点往反方向跑。

标定值在 upem 2048 上按笔画厚度实测（拉丁横切 `l` 量竖笔，中文竖切 `一` 量横笔）：

- 拉丁 Regular `l` = 158（Mono 族）/ 174（Propo 族），真 Bold = 234 / 257。
  Regular 外扩 **35** 得 234，与真 Bold 等价；内缩 **17** 得 124 ≈ 细体。
- 中文 `一`：Light 111、Regular 132、Medium 158。Medium 外扩 **19** 得 196，
  与 Regular 之比 1.48，正好等于拉丁 Bold/Regular 的 234/158 = 1.48——同一行中英文
  看起来一样重。再往上加字就糊了（文楷字身小、笔画密），所以停在 19。
- 倾斜用 0.2（= 11.31°）。拉丁**不做**斜切——上游 Italic 是重绘的（`l` 轮廓点 20→41、
  `H` 的 bbox 从 111–1016 变成 8–1176），斜切复原不出来。中间产物的 `post.italicAngle`
  写 `-11.459`（= -degrees(0.2)）；最终字体沿用拉丁基面的 `-11.0`。
- 拉丁压到 1024 网格用**等比**缩放（1126 → 1024，宽高同缩 0.909）：源字体的宽高比
  本来就该保留，只压 X 会把拉丁拉高 10%，在中文行里显得又瘦又高。

## 产物规格

| 项 | 值 |
| --- | --- |
| 族名 / 面 | `CodeNewRoman WenKai`、`CodeNewRoman WenKai Mono` × Light/Regular/Bold/LightItalic/Italic/BoldItalic |
| unitsPerEm | 2048 |
| 步进（Mono 族） | 拉丁 1024（半格）、CJK 2048（两格）；`fc-query` 报 `spacing=Dual` |
| 步进（Propo 族） | CJK 2048，拉丁保持上游宽度。只有上游 Propo **Regular** 源真做了比例化（`i`=1020、`j`=831、`l`=971），所以 Light / Regular 面步进不恒定；`Bold`/`Italic`/`BoldItalic` 面上游本身就是 1126 等宽副本。`fc-query` 不报 `spacing`（不声明 Dual） |
| 字形数 | 55609–55638（比例族直立 55609 / 等宽族直立 55629；倾斜面各 +9） |
| cmap 码位 | 55109（六面一致） |
| 彩色表 | 无（emoji 交给系统 fallback） |
| 连字 | GSUB 172 条（Nerd Fonts 图标连字），40 个 lookup |
| 单面体积 | 26.8–31.3 MB（Bold 最小、LightItalic 最大；字越细轮廓点越多） |
| 组成版本 | CodeNewRoman NF Mono/Propo 2.00（Nerd Fonts 3.4.0）+ LXGW WenKai 1.522 |
| hhea | ascent 1884 / descent -514 / lineGap 0 |

CJK 覆盖（默认预算 52000，实测产物）：

| 区段 | 覆盖 |
| --- | --- |
| 基本汉字 U+4E00–9FFF | 20992 / 20992（全） |
| 谚文 U+AC00–D7A3 | 11172 / 11172（全） |
| 扩展 A U+3400–4DBF | 6592 / 6592（全） |
| 扩展 B 及以后 U+20000–3FFFF | 2304 |
| 假名 U+3040–30FF + U+31F0–31FF | 189/192 + 16/16 = 205 |
| 注音 / CJK 标点 / 部首 | 43/48、60/64、115/128 |
| 带圈括号 / 兼容汉字 / 全角 / 竖排 | 255/256、368/512、225/240、32/32 |
| Nerd Fonts 图标：BMP 私用区 U+E000–F8FF | 3508 |
| Nerd Fonts 图标：平面 15 私用区 U+F0000+ | 6896 |

彩色 emoji 区（U+1F000–EFFFF）一个码位都没有：emoji 全部交给系统 fallback。

## 自检项目

`check_font.py` 会在每次构建后运行（CI 也一样），断言的都是“字体坏了就会出现”的东西：

- 是 TrueType（`glyf`）而非遗留 CFF，upem = 2048，`post` 格式 2
- `head.created/modified` 等于常量 `SOURCE_DATE`（可复现）
- cmap 覆盖 ASCII / Nerd Fonts 图标(PUA) / 汉字 / 假名 / 注音 / 谚文 / 自绘圆头
- **不含 `COLR`/`CPAL`/`CBDT`**（防止 emoji 表被误加回来）
- 等宽族 2:1 网格：拉丁 1024、汉字 2048、圆头 1024；ASCII 步进必须全是 1024
- 比例族：汉字 2048，ASCII 最大步进 > 1024（即没被压成半格）
- `◖`/`◗` 高度 = 行高（`ascent - descent + lineGap`），外缘分别贴左/右格边
- **笔画宽度落在该面该族的标定区间**——这是唯一能抓出“字重没生效/加过头”的断言；
  拉丁横切 `l` 的 40% 高度量竖笔，中文竖切 `一` 的 50% 宽度量横笔（不用 `十`：
  字重一变横笔位置就变，同一个 y 高度可能切到横笔、也可能全切空）。
  拉丁量 `l` 的 40% 高度，中文量 `十` 的 20% 高度（量 50% 会量到横笔）
- `OS/2.usWeightClass` / `fsSelection` / `head.macStyle` 与面名一致，
  `post.italicAngle` 非零当且仅当是倾斜面
- 字形前缀 `wk.` 存在、**`em.` 不存在**（说明 CJK 拼进来且没混入 emoji）
- `name` 表族名/字重/PostScript 名与构建参数一致，且保留上游版权与 OFL 声明
- `OS/2` PANOSE 比例值（Mono 9 / Propo 2）

## 复现性与校验

- **输入锁定**：上游字体只认 `fetch-sources.sh` 里的版本 + SHA-256（逐个文件校验）；
  构建依赖固定在 `requirements.txt`；`head.created` / `head.modified` 写死为常量
  `SOURCE_DATE`。
- 同一环境下重复执行 `./build.sh`，产物逐字节一致（连跑多次哈希相同）。
  把同一份代码 clone 到别的目录重建，产物体积与语义一致，但哈希可能不同（见下一条）。
- **跨环境不要假设哈希相同**：fontTools 打包 GSUB 等 OT 表时用子表对象的地址
  （`otBase._gatherTables` 里的 `id()` 已访问表）做去重记录，地址复用会让相同输入
  产出体积、语义完全相同、字节布局不同的表。所以发布产物的权威校验值是 Release
  附件里的 `SHA256SUMS.txt`，而不是某个“应当恒定”的哈希。
- 比哈希更硬的保证是 `check_font.py`：每次构建都会跑，断言的是字体能不能用
  （等宽网格、码位覆盖、字重区间、连字、命名、圆头几何），而不是字节长什么样。

## 已知限制

- **CJK 是按预算裁剪的**：默认 52000 已能全收文楷的 42375 个 CJK 字形（含扩展 A 全部），
  扩展 B 及以后只剩 2304 个码位（生僻字、古籍用字基本没有——上游文楷本身也只收了这些）。
- **没有 emoji**：U+1F000–EFFFF 一个码位都没有，彩色 emoji 全部回落到系统 emoji 字体
  （风格与正文不同，但不会出现豆腐块）。上游图标补丁只占 BMP 私用区 3508 个 + 平面 15
  私用区 6896 个码位。早期版本曾内嵌 Twemoji COLRv0，因为跨平台渲染差异（COLRv1 至今
  Safari/iOS 不支持、不支持 COLR 的渲染器把 emoji 显示成空白）和 `maxp.numGlyphs` 上限
  而移除。
- **字重是算法补的**：Light/Bold 靠斜接位移整数外扩/内缩，密集笔画（如 `疊`、`鬱`）
  在大字重下会比原生设计略拥挤，但笔画间的粗细比例是保住的（每条边等量外移）。
  中文 Bold 的 `一` 厚度 = 196（Regular 132，比值 1.48），与拉丁 Bold/Regular 的
  234/158 = 1.48 对齐；文楷字身小、笔画密，再往上加会糊，所以没有拉到拉丁那样的绝对宽度。
- **倾斜的 CJK 是机械 shear**：上游文楷没有斜体面，0.2 斜切会让笔画在水平方向略变粗，
  但它是唯一不需要额外源字体的方案。
- **无 hinting**：轮廓只做数字化，不做指令级微调，清晰度取决于系统 rasterizer
  与终端（现代 Linux/macOS 渲染无碍）。
- **构建脚本在 Linux 上验证**；产物是标准 TTF，可在任何平台使用，但 Windows 未实测。

## 目录结构与文件

```
build.sh             一键构建入口（依赖安装 + 源字体 + middle + 合并 + 自检 + 打包）
build_font.py        核心：CFF->TrueType 转曲、缩放、改字重、倾斜、合并、cmap 处理
check_font.py        产物自检（本地构建与 CI 都跑）
fetch-sources.sh     下载并逐文件校验上游源字体（版本 + SHA-256 锚点唯一处）
requirements.txt     构建依赖（固定的 fontTools 版本）
src/original/        上游源字体        （gitignore，按需下载）
src/middle/          中间产物 24 个    （gitignore）
src/final/           最终字体 12 个    （gitignore）
.github/workflows/   CI：Release 发布 / 冒烟构建
```

## 许可

| 对象 | 许可 |
| --- | --- |
| 本仓库脚本与文档（`build_font.py`、`build.sh`、`check_font.py`、`fetch-sources.sh` 等） | MIT，见 [LICENSE](LICENSE) |
| 构建出的字体 | **SIL OFL 1.1**，见 [LICENSE-OFL.txt](LICENSE-OFL.txt) |

生成字体是上游字体的演绎作品，**必须继续以 OFL 1.1 分发字体本体**（OFL 不允许换许可）。
族名不含上游保留字体名，逐项核对见 [ATTRIBUTION.md](ATTRIBUTION.md)。

## 上游与致谢

- [Code New Roman](https://github.com/ryanoasis/nerd-fonts/tree/master/src/unpatched-fonts/CodeNewRoman) © 2014 Sam Radian
- [Nerd Fonts](https://github.com/ryanoasis/nerd-fonts)（图标补丁，v3.4.0）
- [LXGW WenKai / 霞鹜文楷](https://github.com/lxgw/LxgwWenKai) © 2021-2026 LXGW（v1.522）
- [Klee](https://github.com/fontworks-fonts/Klee) © 2020 The Klee Project Authors

## English

`CodeNewRomanWenKai` builds **CodeNewRoman WenKai** / **CodeNewRoman WenKai Mono**:
a terminal font that merges Nerd Fonts-patched *Code New Roman* (Latin + icons) with
*LXGW WenKai* (CJK) into two 6-face families (Light/Regular/Bold × upright/italic),
with a strict 2:1 monospace grid (Latin 1024 / CJK 2048 units per em). No color emoji
is embedded — those fall back to the system emoji font.

Prebuilt fonts are attached to each [release](https://github.com/waittide/CodeNewRomanWenKai/releases);
`./build.sh` rebuilds them from pinned upstream sources (versions + SHA-256 in
`fetch-sources.sh`) and runs `check_font.py` on every output. Generated fonts are
Modified Versions licensed under the SIL OFL 1.1; build scripts are MIT.
