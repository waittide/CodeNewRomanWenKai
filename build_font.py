#!/usr/bin/env python3
"""
把 Nerd Fonts 的拉丁字形 + LXGW 文楷的 CJK 字形合成一个 TTF。

分两个阶段，对应仓库里的两层目录:

  python3 build_font.py middle --origdir src/original --middledir src/middle
      原始下载字体 -> 中间产物：统一 upem 2048、补齐六面字重/斜体

  python3 build_font.py merge --middledir src/middle --style Regular \
      --latin mono --family "CodeNewRoman WenKai Mono" --out src/final/....ttf
      中间产物 -> 最终字体：拉丁 + CJK 拼成一个文件

常规用法是仓库根目录的 ./build.sh（它负责装依赖、拉源字体、循环调这两个子命令）。

设计要点
  * 全部统一到 upem=2048；拉丁面保持原有 gid 顺序，因此其 GSUB/GPOS 仍然有效
  * CJK 字形的名字加 wk. 前缀，避免与拉丁撞名（两张源表都有 uni0000 这类名字）
  * 不含 emoji：彩色 emoji 依赖 COLR/CPAL 或 CBDT，跨平台一致性差且吃满 maxp.numGlyphs，
    交给系统 emoji 字体 fallback（终端/编辑器都支持）
  * 上游字重不全，缺的用量化调整补：
      拉丁  没有 Light / BoldItalic -> Regular、Italic 用斜接位移内缩/外扩
      中文  没有 Bold / Italic      -> Medium 外扩当粗体，斜体靠 shear 机械倾斜
    参数见 LIGHT_SHRINK / LATIN_BOLD_GROW / CJK_BOLD_GROW / CJK_SHEAR 上方注释
    （都是按笔画宽度实测标定的）
"""
import argparse
import math
import os

from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.recordingPen import DecomposingRecordingPen

UPEM = 2048
LATIN_ADVANCE = 1024          # 半格宽 = 0.5em（upem 2048）：与 CJK 的 2048 构成严格 2:1 等宽网格，
                              # fontconfig 才会判为 dual（等宽），汉字也正好填满 2 个格
LATIN_SRC_ADVANCE = 1126      # CodeNewRoman Nerd Font Mono 原始步进；Mono 族整面等比压到 1024/1126
                              # （宽高同缩 0.909，保留源字体的宽高比；只压 X 会把拉丁拉高 10%）
CJK_SRC_UPEM = 1000           # LXGW WenKai 源字体的 upem

# 字重/斜体的量化标定（单位：upem 2048 的字体单位，数值来自笔画宽度实测）
#   拉丁 `l` 竖笔：Regular 158、真 Bold 234、Italic 164（Mono 族）
#   中文 `一` 横笔厚度：Light 111、Regular 132、Medium 158
# adjust_weight 是「斜接位移」：每条直线边精确外移 r，所以笔画增厚 = 2r。
# 拉丁 Regular 内缩 17 -> 竖笔 124（对齐中文 Light 的 111~123）
LIGHT_SHRINK = 17
# 拉丁 Italic 外扩 35 -> 164 + 70 = 234（= 真 Bold 的宽度，斜体粗体没有源，只能这么造）
LATIN_BOLD_GROW = 35
# 中文 Medium 外扩 19 -> 158 + 38 = 196，与 Regular 132 之比 1.48，
# 正好等于拉丁 Bold/Regular 的 234/158 = 1.48 —— 中英在同一行里看起来一样重。
# （旧实现用 35 配「逐点法线推」：视笔画粗细不等量外扩，粗笔 +52、4 点小「口」才 +19，
#   结果同一字内粗细差被放大，大字重也偏重 —— 见 README「字重与倾斜怎么来的」）
CJK_BOLD_GROW = 19
CJK_SHEAR = 0.2               # 11.31°，与 CNR Italic 自带的 post.italicAngle -11.0 基本一致

# 这些区段优先用 WenKai（中文/日文/韩文排版）
CJK_PREFER = [
    (0x2E80, 0x2EFF), (0x2F00, 0x2FDF), (0x3000, 0x303F), (0x3040, 0x30FF),
    (0x3100, 0x312F), (0x31A0, 0x31BF), (0x31F0, 0x31FF), (0x3200, 0x32FF),
    (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xA000, 0xA4CF), (0xAC00, 0xD7A3),
    (0xF900, 0xFAFF), (0xFE30, 0xFE4F), (0xFF00, 0xFFEF), (0x20000, 0x2FA1F),
]


def in_ranges(cp, ranges):
    for a, b in ranges:
        if a <= cp <= b:
            return True
    return False


# ---------------------------------------------------------------- 重命名
def rename_glyphs(font, prefix):
    """给字体里所有字形加前缀，并把 glyf 组件 / hmtx / cmap 里的引用一并改名"""
    order = font.getGlyphOrder()
    mapping = {n: prefix + n for n in order}

    glyf = font['glyf']
    glyf.ensureDecompiled()
    new = {}
    for n in order:
        g = glyf[n]
        if g.isComposite():
            for c in g.components:
                if c.glyphName in mapping:
                    c.glyphName = mapping[c.glyphName]
        new[mapping[n]] = g
    glyf.glyphs = new

    for table in ('hmtx', 'vmtx'):
        if table in font:
            t = font[table]
            t.metrics = {mapping.get(k, k): v for k, v in t.metrics.items()}

    font.setGlyphOrder([mapping[n] for n in order])
    glyf.setGlyphOrder(font.getGlyphOrder())

    for st in font['cmap'].tables:
        if getattr(st, 'cmap', None):
            st.cmap = {cp: mapping.get(n, n) for cp, n in st.cmap.items()}
        uvs = getattr(st, 'uvsDict', None)
        if uvs:
            for vs, recs in uvs.items():
                uvs[vs] = [(cp, mapping.get(n, n) if n else None) for cp, n in recs]
    return mapping


# ---------------------------------------------------------------- 变换
MITER_LIMIT = 4.0             # 斜接比上限 1/cos(半角)，超过按上限截断（等价 bevel）


def _unit(dx, dy):
    ln = (dx * dx + dy * dy) ** 0.5
    if ln < 1e-9:
        return None
    return dx / ln, dy / ln


def _shoelace(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a * 0.5


def _offset_contour(pts, r):
    """把一个闭合轮廓的每个点沿角平分线外移 r（r<0 内移），返回新坐标列表。

    法线取自「进入线段」和「离开线段」各自的真实方向，再取两者角平分线：
      - 直线边内部：两条法线相同，位移 = r（每条边精确外移 r）
      - 直角拐点：两条法线成 90°，位移 = r·√2，两个方向各偏 r —— 边依然是 r
      - 180° 折返：法线相反，角平分线长度为 0，不动（否则会拉出长刺）
    这就是 FontForge `lj_miter` 描边外扩的数学，但只做位移、不做布尔合并：
    TrueType 的非零环绕规则会自动吃掉外扩产生的自交。
    """
    n = len(pts)
    if n < 3:
        return None
    area = _shoelace(pts)
    if abs(area) < 1e-6:
        return None
    geo = 1.0 if area > 0 else -1.0     # 几何外法线：逆时针取右手法线，顺时针取左手法线
    out = []
    for i in range(n):
        px, py = pts[i]
        t_in = _unit(px - pts[(i - 1) % n][0], py - pts[(i - 1) % n][1])
        t_out = _unit(pts[(i + 1) % n][0] - px, pts[(i + 1) % n][1] - py)
        if t_in is None or t_out is None:
            out.append((px, py))
            continue
        bx = t_in[1] * geo + t_out[1] * geo
        by = -t_in[0] * geo - t_out[0] * geo
        bl = (bx * bx + by * by) ** 0.5
        if bl < 1e-6:
            out.append((px, py))
            continue
        ratio = 2.0 / bl                # = 1/cos(半角)
        if ratio > MITER_LIMIT:
            ratio = MITER_LIMIT
        d = r * ratio
        out.append((px + bx / bl * d, py + by / bl * d))
    return out


def adjust_weight(font, strength, skip_icons=True):
    """几何改重：strength > 0 变粗，< 0 变细，单位是字体单位（upem 2048）。

    每条直线边精确外移 strength，因此笔画增厚恒为 2·strength —— 细笔和粗笔增量相同。
    洞（内轮廓）反向移动，洞随字号一起变胖/变瘦。
    不用 FreeType 的 FT_Outline_Embolden — 它的方向启发式在同一个轮廓里会让部分顶点
    往反方向走；也不用 FontForge 的 changeWeight（它的 remove-overlap 在这些二次曲线
    轮廓上会直接产坏字形）。
    """
    glyf = font['glyf']
    glyf.ensureDecompiled()
    # 反查 cmap：只把「纯图标」字形排除在外（改重会毁掉发丝级图标，如 dev-electron）
    rev = {}
    for cp, gn in font['cmap'].getBestCmap().items():
        rev.setdefault(gn, []).append(cp)

    def is_icon(gn):
        cps = rev.get(gn)
        if not cps:
            return False
        return all(0xE000 <= cp <= 0xF8FF or cp in (0x23FB, 0x23FC, 0x23FD, 0x23FE,
                                                    0x2665, 0x26A1, 0x2B58) for cp in cps)

    stats = {'ok': 0, 'degenerate': 0, 'icon_kept': 0}
    for name in font.getGlyphOrder():
        g = glyf[name]
        if g.numberOfContours <= 0:
            continue
        if skip_icons and is_icon(name):
            stats['icon_kept'] += 1
            continue
        coords = g.coordinates
        # 先切出各轮廓：外轮廓与洞的绕向相反，靠「主导绕向」区分
        conts = []
        start = 0
        for end in g.endPtsOfContours:
            conts.append((list(range(start, end + 1)),
                          [(coords[i][0], coords[i][1]) for i in range(start, end + 1)]))
            start = end + 1
        areas = [_shoelace(pts) for _, pts in conts]
        if not areas or max(abs(a) for a in areas) < 1e-3:
            stats['degenerate'] += 1
            continue
        dom = areas[max(range(len(areas)), key=lambda k: abs(areas[k]))] > 0
        for (idxs, pts), area in zip(conts, areas):
            outer = (area > 0) == dom
            moved = _offset_contour(pts, strength if outer else -strength)
            if moved is None:
                stats['degenerate'] += 1
                continue
            for i, (x, y) in zip(idxs, moved):
                coords[i] = (int(round(x)), int(round(y)))
            stats['ok'] += 1
        g.coordinates = coords
        g.recalcBounds(glyf)
    return stats


def shear_glyf(font, shear):
    """机械倾斜：非复合字形直接改坐标，复合字形先分解再 shear（两遍扫描，避免嵌套复合被重复倾斜）"""
    glyf = font['glyf']
    glyf.ensureDecompiled()
    order = font.getGlyphOrder()
    glyph_set = font.getGlyphSet()

    snapped = {}
    for name in order:                        # 第一遍只读：此时 glyf 还没被改动
        if glyf[name].isComposite():
            rec = DecomposingRecordingPen(glyph_set)
            glyph_set[name].draw(rec)
            snapped[name] = rec
    for name, rec in snapped.items():
        pen = TTGlyphPen(None)
        rec.replay(TransformPen(pen, (1, 0, shear, 1, 0, 0)))
        glyf[name] = pen.glyph()
    for name in order:
        g = glyf[name]
        if g.numberOfContours > 0:
            coords = g.coordinates
            for i in range(len(coords)):
                x, y = coords[i]
                coords[i] = (int(round(x + shear * y)), y)
            g.coordinates = coords
            g.recalcBounds(glyf)
    return len(snapped)


def scale_in_place_xy(f, fx, fy):
    """按 (fx, fy) 缩放 glyf 坐标（含复合组件位移）与 hmtx/vmtx 步进；upem 不变"""
    glyf = f['glyf']
    glyf.ensureDecompiled()
    for name in f.getGlyphOrder():
        g = glyf[name]
        if g.isComposite():
            for c in g.components:
                c.x = int(round(c.x * fx))
                c.y = int(round(c.y * fy))
        if g.numberOfContours > 0:
            coords = g.coordinates
            for i in range(len(coords)):
                coords[i] = (int(round(coords[i][0] * fx)), int(round(coords[i][1] * fy)))
            g.coordinates = coords
            g.recalcBounds(glyf)
    for tag in ('hmtx', 'vmtx'):
        if tag in f:
            t = f[tag]
            t.metrics = {n: (int(round(a * fx)), int(round(b * fy)))
                         for n, (a, b) in t.metrics.items()}


def scale_in_place(f, factor):
    """等比缩放"""
    scale_in_place_xy(f, factor, factor)


# ---------------------------------------------------------------- 公共表处理
SOURCE_DATE = 3700000000          # 固定 1904 纪元秒（int），保证构建可复现


def _prep_tt(f):
    """保存为 TTF 前要有的公共表/字段"""
    f['head'].created = SOURCE_DATE
    f['head'].modified = SOURCE_DATE
    glyf = f['glyf']
    glyf.ensureDecompiled()
    for n in f.getGlyphOrder():
        g = glyf[n]
        if g.numberOfContours == 0:
            g.xMin = g.yMin = g.xMax = g.yMax = 0
        elif not hasattr(g, 'xMin'):
            g.recalcBounds(glyf)
    if 'loca' not in f:
        f['loca'] = newTable('loca')
    f['head'].indexToLocFormat = 1
    f['head'].unitsPerEm = UPEM
    f['maxp'].tableVersion = 0x00010000
    f['maxp'].numGlyphs = len(f.getGlyphOrder())
    for attr, val in (('maxZones', 1), ('maxTwilightPoints', 0), ('maxStorage', 0),
                      ('maxFunctionDefs', 0), ('maxInstructionDefs', 0),
                      ('maxStackElements', 0), ('maxSizeOfInstructions', 0),
                      ('maxComponentElements', 1), ('maxComponentDepth', 1)):
        if not hasattr(f['maxp'], attr):
            setattr(f['maxp'], attr, val)
    try:
        f['maxp'].recalc(f)
        f['hhea'].recalc(f)
    except Exception as e:                     # 某些源缺可选字段时 recalc 会挑剔，不值得为它中断构建
        print('  表重算跳过:', e, flush=True)
    if 'post' in f:
        f['post'].formatType = 2.0        # 必须保留字形名字，否则重载后 GSUB/cmap 引用全部错位
        f['post'].extraNames = []         # 必须清空：否则会把原字体的 extraNames 带过去，索引超 uint16
        f['post'].mapping = {}
    f.sfntVersion = '\x00\x01\x00\x00'


def apply_names(f, family, sub, version, detail, copyright_str, license_str):
    """写 name 表（Mac + Windows 两套编码各一份，老程序只认 (1,0)）"""
    ps = f'{family.replace(" ", "")}-{sub}'
    full = f'{family} {sub}'
    version_str = f'{ps};{version};{detail}'               # nameID 3: 唯一标识（含组成版本）
    version_name = f'Version {version};{detail}'           # nameID 5: fc-scan 显示的就是它
    nt = f['name']
    for nid, val in ((1, family), (2, sub), (3, version_str), (4, full), (5, version_name),
                     (6, ps), (16, family), (17, sub),
                     (0, copyright_str), (13, license_str), (14, 'https://openfontlicense.org')):
        nt.setName(val, nid, 3, 1, 0x409)
        nt.setName(val, nid, 1, 0, 0)
    trademark = nt.getDebugName(7)
    if trademark:                          # 保留上游商标声明（Code New Roman）
        nt.setName(trademark, 7, 3, 1, 0x409)
        nt.setName(trademark, 7, 1, 0, 0)
    return ps


# ---------------------------------------------------------------- 中间产物
# 六面：两份源字体都缺 Light / BoldItalic，中文还缺 Bold / Italic
#   style: (拉丁源面, 拉丁改重量, 中文源字重, 中文改重量, 倾斜)
STYLE_SPEC = {
    #            拉丁源面    拉丁改重         中文源字重  中文改重         倾斜
    'Light':       ('Regular', -LIGHT_SHRINK,     'Light',   0,               0.0),
    'Regular':     ('Regular', 0,                 'Regular', 0,               0.0),
    'Bold':        ('Bold',    0,                 'Medium',  +CJK_BOLD_GROW,  0.0),
    'LightItalic': ('Italic',  -LIGHT_SHRINK,     'Light',   0,               CJK_SHEAR),
    'Italic':      ('Italic',  0,                 'Regular', 0,               CJK_SHEAR),
    'BoldItalic':  ('Italic',  +LATIN_BOLD_GROW,  'Medium',  +CJK_BOLD_GROW,  CJK_SHEAR),
}
STYLE_META = {
    # fsSelection: bit0=ITALIC, bit5=BOLD, bit6=REGULAR（bit6 只能与两者互斥，同时置位会被 fontTools 告警）
    'Light':       dict(weight=300, mac=0, fs=0x40),
    'Regular':     dict(weight=400, mac=0, fs=0x40),
    'Bold':        dict(weight=700, mac=1, fs=0x20),
    'LightItalic': dict(weight=300, mac=2, fs=0x01),
    'Italic':      dict(weight=400, mac=2, fs=0x01),
    'BoldItalic':  dict(weight=700, mac=3, fs=0x21),
}
STYLES = list(STYLE_SPEC)

# 四个源组：目录名 -> (源文件前缀, 产出的族名, 是否压到半格网格)
LATIN_GROUPS = {
    'codenewroman':      ('CodeNewRomanNerdFontPropo', 'CodeNewRoman',       False),
    'codenewroman_mono': ('CodeNewRomanNerdFontMono',  'CodeNewRoman Mono',  True),
}
CJK_GROUPS = {
    'lxgw':      ('LXGWWenKai',     'LXGW WenKai'),
    'lxgw_mono': ('LXGWWenKaiMono', 'LXGW WenKai Mono'),
}

CNR_COPYRIGHT = 'Code New Roman: \u00a9 2014 Sam Radian. Nerd Fonts patching (icons): MIT License.'
CNR_LICENSE = ('Code New Roman: SIL Open Font License 1.1 (http://scripts.sil.org/OFL). '
               'Nerd Fonts patching (icons): Nerd Fonts 3.4.0, MIT License.')
LXGW_COPYRIGHT = ('LXGW WenKai: Copyright 2021-2026 LXGW (https://github.com/lxgw/LxgwWenKai), '
                  'Copyright 2020 The Klee Project Authors '
                  '(https://github.com/fontworks-fonts/Klee).')
LXGW_LICENSE = ('LXGW WenKai (incl. Klee parts): SIL Open Font License 1.1 '
                '(https://openfontlicense.org).')
NF_DETAIL = 'Nerd Fonts 3.4.0'
WK_VERSION = '1.522'
MIDDLE_VERSION = '0.6'         # middle 只是中间产物，版本号与最终字体分开


def build_latin_face(src, dst, grid, style, family):
    """Nerd Font 的 OTF(CFF) -> TTF(glyf)，按面改重"""
    f = TTFont(src, recalcTimestamp=False)   # 不自作主张改 head.modified，构建才可复现
    glyph_set = f.getGlyphSet()
    order = f.getGlyphOrder()
    glyf = newTable('glyf')
    glyf.glyphs = {}
    glyf.glyphOrder = order
    for name in order:
        pen = TTGlyphPen(None)
        glyph_set[name].draw(Cu2QuPen(pen, 0.6, reverse_direction=True))
        glyf[name] = pen.glyph()
    f['glyf'] = glyf
    for tag in ('CFF ', 'VORG', 'CFF2', 'PfEd'):
        if tag in f:
            del f[tag]
    if grid:
        # 拉丁等比压到 0.5em 网格（1126 -> 1024），保持源字体的宽高比例，
        # 不额外拉高——上游 CodeNewRoman 的小写本来就比汉字矮一截。
        scale_in_place(f, LATIN_ADVANCE / float(LATIN_SRC_ADVANCE))
    _adjust_meta(f, style)
    _, delta, _, _, _ = STYLE_SPEC[style]
    if delta:
        stats = adjust_weight(f, delta)
        print(f'    改重 {delta:+d}: {stats}', flush=True)
    _prep_tt(f)
    apply_names(f, family, style, MIDDLE_VERSION, f'{NF_DETAIL};CodeNewRoman 2.00',
                CNR_COPYRIGHT, CNR_LICENSE)
    f.save(dst)
    return dst


def build_cjk_face(src, dst, style, family):
    """文楷 -> upem 2048，按面改重/倾斜，加 wk. 前缀"""
    f = TTFont(src, recalcTimestamp=False)
    scale_in_place(f, UPEM / float(CJK_SRC_UPEM))
    _, _, cjk_src, delta, shear = STYLE_SPEC[style]
    if shear:
        n = shear_glyf(f, shear)
        print(f'    倾斜 {shear}: 分解复合字形 {n} 个', flush=True)
    if delta:
        stats = adjust_weight(f, delta)
        print(f'    改重 {delta:+d}: {stats}', flush=True)
    for tag in ('GPOS', 'GSUB', 'GDEF', 'vhea', 'vmtx', 'gasp', 'prep', 'FFTM', 'meta'):
        if tag in f:
            del f[tag]
    rename_glyphs(f, 'wk.')
    _adjust_meta(f, style)
    _prep_tt(f)
    if shear:
        f['post'].italicAngle = -math.degrees(CJK_SHEAR)
    apply_names(f, family, style, MIDDLE_VERSION, f'LXGWWenKai {WK_VERSION}',
                LXGW_COPYRIGHT, LXGW_LICENSE)
    f.save(dst)
    return dst


def _adjust_meta(f, style):
    """OS/2 字重/风格位 + head.macStyle"""
    meta = STYLE_META[style]
    os2 = f['OS/2']
    os2.usWeightClass = meta['weight']
    os2.fsSelection = meta['fs']
    f['head'].macStyle = meta['mac']


def do_middle(args):
    O, M = args.origdir, args.middledir
    for group, (prefix, family, grid) in LATIN_GROUPS.items():
        outdir = os.path.join(M, group)
        os.makedirs(outdir, exist_ok=True)
        for style, (src_style, _, _, _, _) in STYLE_SPEC.items():
            src = os.path.join(O, group, f'{prefix}-{src_style}.otf')
            dst = os.path.join(outdir, f'{family.replace(" ", "")}-{style}.ttf')
            print(f'latin[{group}] {style} <- {os.path.basename(src)}', flush=True)
            build_latin_face(src, dst, grid, style, family)
    for group, (prefix, family) in CJK_GROUPS.items():
        outdir = os.path.join(M, group)
        os.makedirs(outdir, exist_ok=True)
        for style, (_, _, src_weight, _, _) in STYLE_SPEC.items():
            src = os.path.join(O, group, f'{prefix}-{src_weight}.ttf')
            dst = os.path.join(outdir, f'{family.replace(" ", "")}-{style}.ttf')
            print(f'cjk[{group}] {style} <- {os.path.basename(src)}', flush=True)
            build_cjk_face(src, dst, style, family)
    print('middle done ->', M)


# ---------------------------------------------------------------- 合并
# CJK 取舍优先级（预算内按顺序保留）：越靠前越优先
CJK_PRIORITY = [
    [(0x4E00, 0x9FFF)],                     # 汉字
    [(0x3040, 0x30FF), (0x31F0, 0x31FF)],   # 假名
    [(0x3100, 0x312F)],                     # 注音
    [(0x3000, 0x303F)],                     # CJK 标点
    [(0x2E80, 0x2EFF)],                     # 部首
    [(0x3200, 0x32FF)],                     # 带圈/括号
    [(0xF900, 0xFAFF)],                     # 兼容汉字
    [(0xFF00, 0xFFEF)],                     # 全角
    [(0xFE30, 0xFE4F)],                     # 竖排标点
    [(0xE000, 0xF8FF)],                     # 私用区
    [(0xAC00, 0xD7A3)],                     # 谚文
    [(0x3400, 0x4DBF)],                     # 扩展A
    [(0x20000, 0x2FFFF)],                   # 扩展B 及以后
]


def select_cjk(cjk, budget):
    """按优先级把 CJK 字形（含复合组件）选到 budget 个以内"""
    cm = cjk.getBestCmap()
    glyf = cjk['glyf']
    chosen, cmap_add = {}, {}
    for ranges in CJK_PRIORITY:
        for a, b in ranges:
            for cp in range(a, b + 1):
                g = cm.get(cp)
                if g is None:
                    continue
                need, seen, stack = [], set(), [g]
                while stack:
                    n = stack.pop()
                    if n in seen or n in chosen:
                        continue
                    seen.add(n)
                    need.append(n)
                    gg = glyf[n]
                    if gg.isComposite():
                        stack.extend(c.glyphName for c in gg.components)
                if len(chosen) + len(need) > budget:
                    continue
                for n in need:
                    chosen[n] = True
                cmap_add[cp] = g
    return chosen, cmap_add


def _add_round_caps(font, order):
    """把终端 UI 用的半圆端头 ◖U+25D6/◗U+25D7 画进字体。

    背景：Yazi 之类 TUI 用这两个字符画高亮条/标签页的圆角端头，而两套源字体都没有，
    于是回退到 Adwaita Mono（半圆只有 0.49em 高 ≈ 行高的 39%），端头明显比高亮条矮。
    这里按“直径 = 字体行高(ascent+descent)”自己画，使端头与整行背景等高：
      ◖ 左半圆：外缘贴格子左边缘，平边向内溢出（落在条身里）
      ◗ 右半圆：外缘贴格子右边缘，平边向内溢出
    """
    hhea = font['hhea']
    row = float(hhea.ascent - hhea.descent + hhea.lineGap)
    r = row / 2.0
    cy = (hhea.ascent + hhea.descent) / 2.0
    cell = float(LATIN_ADVANCE)
    K = 0.5522847498 * r                    # cubic 近似四分之一圆的控制点长度

    added = {}
    for cp, right in ((0x25D6, False), (0x25D7, True)):
        cx = r if not right else cell - r    # 外缘贴边
        s = 1.0 if right else -1.0
        qpen = TTGlyphPen(None)
        pen = Cu2QuPen(qpen, 0.6, reverse_direction=False)
        pen.moveTo((cx, cy - r))
        pen.curveTo((cx + s * K, cy - r), (cx + s * r, cy - K), (cx + s * r, cy))
        pen.curveTo((cx + s * r, cy + K), (cx + s * K, cy + r), (cx, cy + r))
        pen.closePath()
        g = qpen.glyph()
        name = 'uni%04X' % cp
        font['glyf'].glyphs[name] = g     # 直接写字典：font['glyf'][n]=g 会顺带追加 glyphOrder，导致重名
        font['hmtx'][name] = (int(round(cell)), int(round(cx - (r if not right else 0))))
        g.recalcBounds(font['glyf'])
        order.append(name)
        added[cp] = name
    font.setGlyphOrder(order)              # 新增字形后同步字形顺序（glyf/maxp 编译都依赖它）
    font['glyf'].setGlyphOrder(order)
    return added


# 目标族：目录名 -> (拉丁源组, 中文源组, 最终族名)
FAMILIES = {
    'mono':  ('codenewroman_mono', 'lxgw_mono', 'CodeNewRoman WenKai Mono'),
    'propo': ('codenewroman',      'lxgw',      'CodeNewRoman WenKai'),
}


def merge_style(args):
    latin_group, cjk_group, default_family = FAMILIES[args.latin]
    family = args.family or default_family
    style = args.style
    latin_path = os.path.join(args.middledir, latin_group,
                              f'{LATIN_GROUPS[latin_group][1].replace(" ", "")}-{style}.ttf')
    cjk_path = os.path.join(args.middledir, cjk_group,
                            f'{CJK_GROUPS[cjk_group][1].replace(" ", "")}-{style}.ttf')
    print(f'--- merging {family} {style}', flush=True)
    print(f'    latin <- {latin_path}\n    cjk   <- {cjk_path}', flush=True)

    merged = TTFont(latin_path, recalcTimestamp=False)
    base_order = list(merged.getGlyphOrder())
    glyf, hmtx = merged['glyf'], merged['hmtx']
    hmtx.metrics = dict(hmtx.metrics)

    cjk = TTFont(cjk_path, recalcTimestamp=False)
    budget = args.cjk_budget
    kept, cjk_cmap = select_cjk(cjk, budget)
    cjk_order = [n for n in cjk.getGlyphOrder() if n in kept]
    print(f'    CJK 字形 {len(cjk_order)}（预算 {budget}）', flush=True)
    for name in cjk_order:
        glyf[name] = cjk['glyf'][name]
        hmtx[name] = cjk['hmtx'][name]

    order = base_order + cjk_order
    for n in order:                          # 合并进来的轮廓可能还缺包围盒
        g = glyf[n]
        if not hasattr(g, 'xMin'):
            if g.numberOfContours == 0:
                g.xMin = g.yMin = g.xMax = g.yMax = 0
            else:
                g.recalcBounds(glyf)
    merged.setGlyphOrder(order)
    glyf.glyphOrder = order
    glyf.glyphs = {n: glyf.glyphs[n] for n in order}
    hmtx.metrics = {n: hmtx.metrics[n] for n in order}

    # 自绘终端 UI 圆头（◖◗），保证与整行高亮背景等高
    cap_cmap = _add_round_caps(merged, order)
    if cap_cmap:
        print('    自绘圆头 %s' % {hex(k): v for k, v in cap_cmap.items()}, flush=True)

    # ---- cmap：拉丁优先，CJK 只在「拉丁没有」或「属于 CJK 区段」时覆盖
    cmap = dict(merged['cmap'].getBestCmap())
    cmap.update(cap_cmap)
    for cp, gname in cjk_cmap.items():
        if cp not in cmap or in_ranges(cp, CJK_PREFER):
            cmap[cp] = gname
    new_cmap = newTable('cmap')
    new_cmap.tableVersion = 0
    new_cmap.tables = []
    for fmt, pid, eid in ((4, 3, 1), (12, 3, 10)):
        st = CmapSubtable.newSubtable(fmt)
        st.platformID, st.platEncID, st.language, st.format = pid, eid, 0, fmt
        st.cmap = dict(cmap) if fmt == 12 else {c: n for c, n in cmap.items() if c <= 0xFFFF}
        new_cmap.tables.append(st)
    for st in cjk['cmap'].tables:        # 源带的 format 14 (UVS) 搬过来，但只保留被预算选中的字形
        if st.format != 14:
            continue
        uvs = {}
        for cp, recs in st.uvsDict.items():
            keep = [(vs, gn) for vs, gn in recs if gn is None or gn in kept]
            if keep:
                uvs[cp] = keep
        if uvs:
            st.uvsDict = uvs
            new_cmap.tables.append(st)
    merged['cmap'] = new_cmap

    # ---- head / maxp / hhea / post
    merged['head'].indexToLocFormat = 1
    merged['head'].unitsPerEm = UPEM
    merged['maxp'].tableVersion = 0x00010000
    merged['maxp'].numGlyphs = len(order)
    merged['hhea'].recalc(merged)
    merged['post'].formatType = 2.0
    _adjust_meta(merged, style)
    # Nerd Fonts 的 Propo 源沿用了上游 mono 的 PANOSE，比例族要改回 2（proportional）
    merged['OS/2'].panose.bProportion = 9 if args.latin == 'mono' else 2

    # ---- name
    cjk_ver = f'LXGW WenKai{" Mono" if cjk_group == "lxgw_mono" else ""} {WK_VERSION}'
    detail = (f'CNR-NF-{"Mono" if args.latin == "mono" else "Propo"} 2.00 '
              f'+ {NF_DETAIL} + {cjk_ver}')
    copyright_str = (f'{CNR_COPYRIGHT} | {LXGW_COPYRIGHT}')
    license_str = (f'{CNR_LICENSE} {LXGW_LICENSE}')
    apply_names(merged, family, style, args.version, detail, copyright_str, license_str)

    merged['head'].created = SOURCE_DATE
    merged['head'].modified = SOURCE_DATE
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    merged.save(args.out)
    print('saved', args.out, os.path.getsize(args.out) // 1024, 'KB', flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('middle', help='原始字体 -> 中间产物（六面）')
    p.add_argument('--origdir', default='src/original')
    p.add_argument('--middledir', default='src/middle')
    p.set_defaults(func=do_middle)

    m = sub.add_parser('merge', help='中间产物 -> 最终字体')
    m.add_argument('--middledir', default='src/middle')
    m.add_argument('--style', choices=STYLES, required=True)
    m.add_argument('--out', required=True)
    m.add_argument('--family', default=None, help='默认按 --latin 取 CodeNewRoman WenKai[Mono]')
    m.add_argument('--latin', choices=list(FAMILIES), default='mono')
    m.add_argument('--version', default='1.0.0')
    m.add_argument('--cjk-budget', type=int, default=52000,
                   help='CJK 字形预算（默认 %(default)s；文楷 CJK 字形合计 42375）')
    m.set_defaults(func=merge_style)

    args = ap.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
