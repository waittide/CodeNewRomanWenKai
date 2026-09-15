#!/usr/bin/env python3
"""
把 拉丁(Nerd Font, CFF) + CJK(LXGW WenKai) + 彩色 emoji(Twemoji COLRv0)
合并成单个 TTF，输出 Regular / Light / Bold / Italic 四个面。

常规用法是仓库根目录的 ./build.sh（它负责装依赖、拉源字体、循环调这两个子命令）,
单独调试时:

  python3 build_font.py parts --partdir parts --sources src [--extra-emoji]
  python3 build_font.py merge --partdir parts --latin mono --style Light \
      --family "CodeNewRoman WenKai Mono" --out dist/CodeNewRomanWenKaiMono-Light.ttf

设计要点
  * 全部统一到 upem=2048；拉丁面保持原有 gid 顺序，因此其 GSUB/GPOS 仍然有效
  * 每个来源的字形都加前缀 (wk. / em.)，避免名字冲突，并据此重命名
    表内所有引用 (glyf 组件 / cmap / COLR paint / GSUB / GPOS / GDEF)
  * emoji 用矢量彩色（COLR + CPAL）并入 glyf 字体；CBDT 位图源也能合，但位图无法随
    网格缩放，只作参考
  * Light 的拉丁用几何内缩（沿轮廓法线向内收缩）生成——FreeType 的
    FT_Outline_EmboldenXY 方向启发式只对“加粗”可靠，取负值会出现部分轮廓反而变粗
  * Italic 的 CJK 用 0.2 shear 机械倾斜（在字形层面重写，不额外增大体积）
"""
import argparse
import os

from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.recordingPen import DecomposingRecordingPen

UPEM = 2048
LATIN_ADVANCE = 1024          # 半格宽 = 0.5em（upem 2048）：与 CJK 的 2048 构成严格 2:1 等宽网格，
                              # fontconfig 才会判为 dual（等宽），汉字/emoji 也正好填满 2 个格
LATIN_SRC_ADVANCE = 1126      # CodeNewRoman Nerd Font Mono 原始步进（拉丁要按 1024/1126 整体缩放）
EMOJI_CELLS = 2               # emoji 占 2 个终端格

# 这些区段优先用 WenKai（中文/日文/韩文排版）
CJK_PREFER = [
    (0x2E80, 0x2EFF), (0x2F00, 0x2FDF), (0x3000, 0x303F), (0x3040, 0x30FF),
    (0x3100, 0x312F), (0x31A0, 0x31BF), (0x31F0, 0x31FF), (0x3200, 0x32FF),
    (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xA000, 0xA4CF), (0xAC00, 0xD7A3),
    (0xF900, 0xFAFF), (0xFE30, 0xFE4F), (0xFF00, 0xFFEF), (0x20000, 0x2FA1F),
]
# 这些区段优先用彩色 emoji
EMOJI_PREFER = [
    (0x1F000, 0x1FAFF), (0x2600, 0x27BF), (0x2B00, 0x2BFF), (0x20E3, 0x20E3),
    (0xFE0F, 0xFE0F),
]

SKIP_ATTRS = {'FeatureTag', 'ScriptTag', 'LanguageTag'}


def in_ranges(cp, ranges):
    for a, b in ranges:
        if a <= cp <= b:
            return True
    return False


# ---------------------------------------------------------------- 通用重命名
def remap_obj(obj, mapping, parent_attr=None, depth=0):
    """把 otTables 对象图里所有字形名字符串重命名（只改名，不动结构）"""
    if depth > 40:
        return obj
    if isinstance(obj, str):
        return mapping.get(obj, obj)
    if isinstance(obj, (int, float, bytes, bool)) or obj is None:
        return obj
    if isinstance(obj, list):
        return [remap_obj(x, mapping, parent_attr, depth + 1) for x in obj]
    if isinstance(obj, tuple):
        return tuple(remap_obj(x, mapping, parent_attr, depth + 1) for x in obj)
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            nk = mapping.get(k, k) if isinstance(k, str) else k
            out[nk] = remap_obj(v, mapping, parent_attr, depth + 1)
        return out
    if hasattr(obj, '__dict__'):
        for attr, val in vars(obj).items():
            if attr in SKIP_ATTRS:
                continue
            setattr(obj, attr, remap_obj(val, mapping, attr, depth + 1))
        return obj
    return obj


def rename_glyphs(font, prefix):
    """给字体里所有字形加前缀，并把各表内引用一并改名"""
    order = font.getGlyphOrder()
    mapping = {n: prefix + n for n in order}

    # glyf 键 + 复合字形组件名
    if 'glyf' in font:
        glyf = font['glyf']
        glyphs = glyf.glyphs if hasattr(glyf, 'glyphs') else None
        if glyphs is None:
            glyf.ensureDecompiled()
            glyphs = glyf.glyphs
        new = {}
        for n in order:
            g = glyphs[n]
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
    if 'glyf' in font:
        font['glyf'].setGlyphOrder(font.getGlyphOrder())

    # cmap（含 format 14 的 uvsDict）
    for st in font['cmap'].tables:
        if getattr(st, 'cmap', None):
            st.cmap = {cp: mapping.get(n, n) for cp, n in st.cmap.items()}
        uvs = getattr(st, 'uvsDict', None)
        if uvs:
            for vs, recs in uvs.items():
                uvs[vs] = [(cp, mapping.get(n, n) if n else None) for cp, n in recs]

    if 'CBLC' in font:
        for strike in font['CBLC'].strikes:
            for ist in strike.indexSubTables:
                if getattr(ist, 'names', None):
                    ist.names = [mapping.get(n, n) for n in ist.names]
    if 'CBDT' in font:
        font['CBDT'].strikeData = [{mapping.get(k, k): v for k, v in d.items()}
                                   for d in font['CBDT'].strikeData]
    for tag in ('GSUB', 'GPOS', 'GDEF', 'COLR', 'kern', 'MATH'):
        if tag in font:
            t = font[tag]
            if tag == 'COLR':
                if getattr(t, 'ColorLayers', None):
                    newcl = {}
                    for base, layers in t.ColorLayers.items():
                        for lr in layers:
                            lr.name = mapping.get(lr.name, lr.name)
                        newcl[mapping.get(base, base)] = layers
                    t.ColorLayers = newcl
                else:
                    remap_colr(t, mapping)
            else:
                remap_obj(t.table, mapping)
    return mapping


def remap_colr(colr, mapping):
    t = colr.table
    if hasattr(t, 'BaseGlyphPaintRecord') and t.BaseGlyphPaintRecord:
        pass
    if getattr(t, 'BaseGlyphList', None) is not None:
        for rec in t.BaseGlyphList.BaseGlyphPaintRecord:
            rec.BaseGlyph = mapping.get(rec.BaseGlyph, rec.BaseGlyph)
            remap_obj(rec.Paint, mapping)
    if getattr(t, 'BaseGlyphRecordArray', None) is not None:
        for rec in t.BaseGlyphRecordArray.BaseGlyphRecord:
            rec.BaseGlyph = mapping.get(rec.BaseGlyph, rec.BaseGlyph)
            for lr in rec.LayerRecord:
                lr.LayerGlyph = mapping.get(lr.LayerGlyph, lr.LayerGlyph)
    if getattr(t, 'LayerList', None) is not None:
        for p in t.LayerList.Paint:
            remap_obj(p, mapping)


# ---------------------------------------------------------------- 变换
def scale_glyph_set(src_font, factor, shear=0.0, out_font=None):
    """把 src 的所有字形按 factor 缩放(+可选 shear)后写入 out_font 的 glyf/hmtx"""
    glyph_set = src_font.getGlyphSet()
    glyf = out_font['glyf']
    hmtx = out_font['hmtx']
    order = src_font.getGlyphOrder()
    for name in order:
        pen = TTGlyphPen(None)
        tf = TransformPen(pen, (factor, 0, shear * factor, factor, 0, 0))
        glyph_set[name].draw(tf)
        g = pen.glyph()
        glyf[name] = g
        adv, lsb = src_font['hmtx'][name]
        hmtx[name] = (int(round(adv * factor)), int(round(lsb * factor)))
    return out_font



def _contour_normals(pts):
    """按 前后点 切线求每个点的单位法线（用于几何内缩/加粗）"""
    n = len(pts)
    out = []
    for i in range(n):
        px, py = pts[(i - 1) % n]
        nx_, ny_ = pts[(i + 1) % n]
        tx, ty = nx_ - px, ny_ - py
        ln = (tx * tx + ty * ty) ** 0.5
        if ln < 1e-6:
            out.append((0.0, 0.0))
        else:
            out.append((-ty / ln, tx / ln))     # 切线左法线
    return out


def _shoelace(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a * 0.5


def thin_glyf(font, strength, skip_icons=True):
    """几何细体化：把每个轮廓沿法线向内收缩 strength 个单位（TrueType 非零环绕会自动处理自交）

    说明：不用 FreeType 的 FT_Outline_Embolden — 它的方向启发式只对“加粗”可靠，
    负值会出现部分轮廓反而变粗（实测 A +2.5%）。
    """
    glyf = font['glyf']
    # 反查 cmap：只把「纯图标」字形排除在外（细体化会毁掉发丝级图标，如 dev-electron）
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
        start = 0
        for end in g.endPtsOfContours:
            idxs = list(range(start, end + 1))
            pts = [(coords[i][0], coords[i][1]) for i in idxs]
            if len(pts) < 3:
                start = end + 1
                continue
            area = _shoelace(pts)
            if abs(area) < 1e-3:
                start = end + 1
                continue
            s = 1.0 if area > 0 else -1.0          # 逆时针为正：收缩要往 -法线 方向
            norms = _contour_normals(pts)
            # 收缩量不能超过轮廓内切半径的估算，避免整块塌陷
            per = sum(((pts[(i + 1) % len(pts)][0] - pts[i][0]) ** 2 +
                       (pts[(i + 1) % len(pts)][1] - pts[i][1]) ** 2) ** 0.5
                      for i in range(len(pts)))
            r = min(strength, 0.45 * abs(area) / max(per, 1e-6) * 2.0)
            if r < 0.5:
                stats['degenerate'] += 1
                start = end + 1
                continue
            for k, i in enumerate(idxs):
                nx_, ny_ = norms[k]
                coords[i] = (int(round(pts[k][0] + s * nx_ * r)),
                             int(round(pts[k][1] + s * ny_ * r)))
            stats['ok'] += 1
            start = end + 1
        g.coordinates = coords
        g.recalcBounds(glyf)
    return stats



# ---------------------------------------------------------------- 各阶段
SOURCE_DATE = 3700000000          # 固定 1904 纪元秒（int），保证构建可复现


def _prep_tt(f):
    """保存为 TTF 前要有的公共表/字段"""
    f['head'].created = SOURCE_DATE
    f['head'].modified = SOURCE_DATE
    if 'glyf' in f:
        glyf = f['glyf']
        glyf.ensureDecompiled()
        for n in f.getGlyphOrder():
            g = glyf[n]
            if g.numberOfContours != 0 and not hasattr(g, 'xMin'):
                g.recalcBounds(glyf)
    if 'glyf' in f and 'loca' not in f:
        f['loca'] = newTable('loca')
    if 'glyf' in f:
        f['head'].indexToLocFormat = 1
    f['head'].unitsPerEm = UPEM
    f['maxp'].numGlyphs = len(f.getGlyphOrder())
    if 'glyf' in f:
        f['maxp'].tableVersion = 0x00010000
        for attr, val in (('maxZones', 1), ('maxTwilightPoints', 0), ('maxStorage', 0),
                          ('maxFunctionDefs', 0), ('maxInstructionDefs', 0),
                          ('maxStackElements', 0), ('maxSizeOfInstructions', 0),
                          ('maxComponentElements', 1), ('maxComponentDepth', 1)):
            if not hasattr(f['maxp'], attr):
                setattr(f['maxp'], attr, val)
        f['maxp'].recalc(f)
        f['hhea'].recalc(f)
    if 'post' in f:
        f['post'].formatType = 2.0        # 必须保留字形名字，否则重载后 COLR/GSUB/cmap 引用全部错位
        # 必须清空：否则会把原字体的 extraNames 一并带过去，索引超过 uint16
        f['post'].extraNames = []
        f['post'].mapping = {}


def otf_to_ttf(src, dst, max_err=0.6, grid=True):
    """CFF(OTF) -> TrueType(glyf)，字形全部展平（upem 已经是 2048）
    grid=True: 拉丁缩到 1024/2048 的 0.5em 半格（等宽族）
    grid=False: 保持原始比例宽度（Propo 不等宽族）"""
    f = TTFont(src, recalcTimestamp=False)   # 不自作主张改 head.modified，构建才可复现
    if 'CFF ' not in f:
        f.save(dst)
        return dst
    glyph_set = f.getGlyphSet()
    order = f.getGlyphOrder()
    glyf = newTable('glyf')
    glyf.glyphs = {}
    glyf.glyphOrder = order
    for name in order:
        pen = TTGlyphPen(None)
        glyph_set[name].draw(Cu2QuPen(pen, max_err, reverse_direction=True))
        glyf[name] = pen.glyph()
    glyf.glyphOrder = order
    f['glyf'] = glyf
    del f['CFF ']
    f.sfntVersion = '\x00\x01\x00\x00'      # 内容已是 glyf，版本号必须改回 TrueType
    if grid:
        # 拉丁整体缩到 0.5em 网格（1126 -> 1024），使 2 格正好等于 CJK 的 1em
        scale_in_place(f, LATIN_ADVANCE / float(LATIN_SRC_ADVANCE))
    for tag in ('VORG', 'CFF2', 'PfEd'):
        if tag in f:
            del f[tag]
    _prep_tt(f)
    f.save(dst)
    return dst


def scale_in_place(f, factor):
    """按 factor 缩放 glyf 坐标（含复合组件位移）与 hmtx/vmtx 步进；upem 不变"""
    glyf = f['glyf']
    glyf.ensureDecompiled()
    for name in f.getGlyphOrder():
        g = glyf[name]
        if g.isComposite():
            for c in g.components:
                c.x = int(round(c.x * factor))
                c.y = int(round(c.y * factor))
        if g.numberOfContours > 0:
            coords = g.coordinates
            for i in range(len(coords)):
                coords[i] = (int(round(coords[i][0] * factor)), int(round(coords[i][1] * factor)))
            g.coordinates = coords
            g.recalcBounds(glyf)
    for tag in ('hmtx', 'vmtx'):
        if tag in f:
            t = f[tag]
            t.metrics = {n: (int(round(a * factor)), int(round(b * factor)))
                         for n, (a, b) in t.metrics.items()}


def build_cjk_part(src, dst, factor=UPEM / 1000.0):
    """WenKai -> upem 2048 的 glyf 字体（加 wk. 前缀）"""
    f = TTFont(src, recalcTimestamp=False)   # 不自作主张改 head.modified，构建才可复现
    scale_in_place(f, factor)
    for tag in ('GPOS', 'GSUB', 'GDEF', 'vhea', 'vmtx', 'gasp', 'prep', 'FFTM'):
        if tag in f:
            del f[tag]
    rename_glyphs(f, 'wk.')
    _prep_tt(f)
    f.save(dst)
    return dst


def build_emoji_part(src, dst):
    """emoji 源 -> upem 2048、emoji 步进=2 格、加 em. 前缀（COLR 矢量 或 CBDT 位图）"""
    f = TTFont(src, recalcTimestamp=False)   # 不自作主张改 head.modified，构建才可复现
    if 'glyf' not in f:                       # CBDT 位图版：位图不能缩放，upem 本就是 2048
        cmapped = set(f.getBestCmap().values())
        m = f['hmtx'].metrics
        for name in list(m.keys()):
            m[name] = (LATIN_ADVANCE * EMOJI_CELLS if name in cmapped else 0, 0)
        for tag in ('vhea', 'vmtx', 'STAT'):
            if tag in f:
                del f[tag]
        rename_glyphs(f, 'em.')
        _prep_tt(f)
        f.save(dst)
        return dst
    adv_emoji = f['hmtx'][f.getBestCmap()[0x1F600]][0]
    factor = (LATIN_ADVANCE * EMOJI_CELLS) / float(adv_emoji)   # 2 格宽
    scale_in_place(f, factor)
    keep_adv = set(f.getBestCmap().values())
    if getattr(f.get('COLR'), 'ColorLayers', None):
        keep_adv |= set(f['COLR'].ColorLayers.keys())
    # lsb 必须等于轮廓 xMin：COLR 图层是按各自 bearing 落位的，lsb 清零会让图层整体错位
    glyf = f['glyf']
    glyf.ensureDecompiled()
    for name in f.getGlyphOrder():
        g = glyf[name]
        if g.numberOfContours == 0:
            g.xMin = g.yMin = g.xMax = g.yMax = 0
        else:
            g.recalcBounds(glyf)
    m = f['hmtx'].metrics
    for name in list(m.keys()):
        m[name] = (LATIN_ADVANCE * EMOJI_CELLS if name in keep_adv else 0,
                   glyf[name].xMin)
    for tag in ('vhea', 'vmtx', 'STAT', 'cvt ', 'gasp', 'FFTM'):
        if tag in f:
            del f[tag]
    rename_glyphs(f, 'em.')
    _prep_tt(f)
    f.save(dst)
    return dst


def do_parts(args):
    os.makedirs(args.partdir, exist_ok=True)
    S = args.sources
    # mono=等宽族（拉丁缩到 0.5em 半格），propo=不等宽族（拉丁保持原生比例宽度）
    for variant, infix, grid in (('mono', 'Mono', True), ('propo', 'Propo', False)):
        for style in ('Regular', 'Bold', 'Italic'):
            path = f'{S}/CodeNewRomanNerdFont{infix}-{style}.otf'
            dst = os.path.join(args.partdir, f'latin-{variant}-{style}.ttf')
            print(f'latin[{variant}] {style} <- {os.path.basename(path)}', flush=True)
            otf_to_ttf(path, dst, grid=grid)
    for weight in ('Light', 'Regular', 'Medium'):
        src = f'{S}/LXGWWenKaiMono-{weight}.ttf'
        if not os.path.exists(src):
            src = f'{S}/LXGWWenKai-{weight}.ttf'
        dst = os.path.join(args.partdir, f'cjk-{weight}.ttf')
        print('cjk', weight, src, '->', dst, flush=True)
        build_cjk_part(src, dst)
    emoji_srcs = {'twemoji': 'twemoji.ttf'}
    if args.extra_emoji:      # 备选源：Noto COLRv1(41863 字形) / CBDT 位图(FreeType 会忽略轮廓)，仅作参考
        emoji_srcs.update({'colr-noto': 'noto-colrv1.ttf', 'cbdt': 'NotoColorEmoji.ttf'})
    for name, fn in emoji_srcs.items():
        path = f'{S}/{fn}'
        if os.path.exists(path):
            print('emoji', name, '->', os.path.join(args.partdir, f'emoji-{name}.ttf'), flush=True)
            build_emoji_part(path, os.path.join(args.partdir, f'emoji-{name}.ttf'))
    print('parts done')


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
    """把终端 UI 用的半圆端头 U+25D6/◗U+25D7 画进字体。

    背景：Yazi 之类 TUI 用这两个字符画高亮条/标签页的圆角端头，而两套源字体都没有，
    于是回退到 Adwaita Mono（半圆只有 0.49em 高 ≈ 行高的 39%），端头明显比高亮条矮。
    这里按“直径 = 字体行高(ascent+descent)”自己画，使端头与整行背景等高：
      ◖ 左半圆：外缘贴格子左边缘，平边向内溢出（落在条身里）
      ◗ 右半圆：外缘贴格子右边缘，平边向内溢出
    8 个面（两族 × 4 粗细/斜体）画法完全一致，不受细体/斜体变换影响。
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
        font['glyf'].glyphs[name] = g          # 直接写字典：font['glyf'][n]=g 会顺带往 glyphOrder 追加，导致重名
        font['hmtx'][name] = (int(round(cell)), int(round(cx - (r if not right else 0))))
        g.recalcBounds(font['glyf'])
        order.append(name)
        added[cp] = name
    font.setGlyphOrder(order)              # 新增字形后同步字形顺序（glyf/maxp 编译都依赖它）
    font['glyf'].setGlyphOrder(order)
    return added


STYLE_SPEC = {
    # style: (latin part, cjk weight, thin strength, italic shear)
    'Regular': ('Regular', 'Regular', 0, 0.0),
    'Light': ('Regular', 'Light', None, 0.0),
    'Bold': ('Bold', 'Medium', 0, 0.0),
    'Italic': ('Italic', 'Regular', 0, 0.2),
}
STYLE_META = {
    'Regular': dict(sub='Regular', weight=400, mac=0, fs=0x40),
    'Light': dict(sub='Light', weight=300, mac=0, fs=0x40),
    'Bold': dict(sub='Bold', weight=700, mac=1, fs=0x20),
    'Italic': dict(sub='Italic', weight=400, mac=2, fs=0x01),
}


def merge_style(args):
    partdir = args.partdir
    latin_name, cjk_weight, thin, shear = STYLE_SPEC[args.style]
    latin_variant = args.latin            # mono | propo
    meta = STYLE_META[args.style]
    print(f'--- merging {args.style} (latin={latin_name}, cjk={cjk_weight}, thin={thin}, shear={shear})', flush=True)

    merged = TTFont(os.path.join(partdir, f'latin-{latin_variant}-{latin_name}.ttf'),
                    recalcTimestamp=False)
    base_order = list(merged.getGlyphOrder())
    if thin is None:                     # Light：拉丁算法内缩
        thin_glyf(merged, args.thin_strength)
    glyf, hmtx = merged['glyf'], merged['hmtx']
    hmtx.metrics = dict(hmtx.metrics)

    cjk = TTFont(os.path.join(partdir, f'cjk-{cjk_weight}.ttf'), recalcTimestamp=False)
    emoji = TTFont(os.path.join(partdir, f'emoji-{args.emoji}.ttf'), recalcTimestamp=False)

    # CJK：按优先级选到预算内（italic 时顺带 shear）；emoji：整份并入
    emoji_order = list(emoji.getGlyphOrder())
    budget = args.cjk_budget
    cjk_kept, cjk_cmap = select_cjk(cjk, budget)
    cjk_order = [n for n in cjk.getGlyphOrder() if n in cjk_kept]
    print(f'    CJK 字形 {len(cjk_order)} (预算 {budget}), emoji 字形 {len(emoji_order)}', flush=True)
    if shear:
        glyph_set = cjk.getGlyphSet()
        for name in cjk_order:
            rec = DecomposingRecordingPen(glyph_set)      # 复合字形必须先分解再 shear
            glyph_set[name].draw(rec)
            pen = TTGlyphPen(None)
            rec.replay(TransformPen(pen, (1, 0, shear, 1, 0, 0)))
            glyf[name] = pen.glyph()
            hmtx[name] = cjk['hmtx'][name]
    else:
        for name in cjk_order:
            glyf[name] = cjk['glyf'][name]
            hmtx[name] = cjk['hmtx'][name]
    for name in emoji_order:
        glyf[name] = emoji['glyf'][name] if 'glyf' in emoji else TTGlyphPen(None).glyph()
        hmtx[name] = emoji['hmtx'][name]

    order = base_order + cjk_order + emoji_order
    for n in order:                          # shear 生成的轮廓需要重算包围盒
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

    # ---- cmap
    cmap = dict(merged['cmap'].getBestCmap())
    cmap.update(cap_cmap)
    for cp, gname in cjk_cmap.items():
        if cp not in cmap or in_ranges(cp, CJK_PREFER):
            cmap[cp] = gname
    for cp, gname in emoji.getBestCmap().items():
        if cp not in cmap or in_ranges(cp, EMOJI_PREFER):
            cmap[cp] = gname
    new_cmap = newTable('cmap')
    new_cmap.tableVersion = 0
    new_cmap.tables = []
    for fmt, pid, eid in ((4, 3, 1), (12, 3, 10)):
        st = CmapSubtable.newSubtable(fmt)
        st.platformID, st.platEncID, st.language, st.format = pid, eid, 0, fmt
        st.cmap = dict(cmap) if fmt == 12 else {c: n for c, n in cmap.items() if c <= 0xFFFF}
        new_cmap.tables.append(st)
    for st in emoji['cmap'].tables:      # 源带的 format 14 (UVS) 直接搬过来
        if st.format == 14:
            new_cmap.tables.append(st)
    # 补 UVS：有些码位被拉丁占了字形（数字/#/* 等），但 emoji 版才是彩色键帽序列的起点。
    # 0031 FE0F 20E3 这类序列必须靠 (0031, FE0F) -> em.u0031 才能接上 ccmp 连字。
    # 含 VS16 的连字（键帽等）需要 FE0F 留在字形流里，这些首字符不能用 UVS 把 VS 吃掉
    vs_first = set()
    if 'GSUB' in emoji:
        for lk in emoji['GSUB'].table.LookupList.Lookup:
            if lk.LookupType != 4:
                continue
            for st in lk.SubTable:
                for first, ligs in st.ligatures.items():
                    for l in ligs:
                        if 'em.ufe0f' in l.Component:
                            vs_first.add(first)
    uvs_pairs = []
    for cp, gname in sorted(emoji.getBestCmap().items()):
        if not str(gname).startswith('em.'):
            continue
        cur = cmap.get(cp)
        if cur is None or cur == gname:
            continue
        if gname in vs_first:
            continue                      # 交给连字处理
        if 0xFE0F in cmap:
            uvs_pairs.append((cp, gname))
    if uvs_pairs and not any(t.format == 14 for t in emoji['cmap'].tables):
        st = CmapSubtable.newSubtable(14)
        st.platformID, st.platEncID, st.language, st.format = 0, 5, 0, 14
        st.cmap = {}                      # fontTools 约定：fmt14 的 cmap 用空 dict 占位
        st.uvsDict = {0xFE0F: sorted(uvs_pairs)}
        new_cmap.tables.append(st)
        print('    补 UVS 条目 %d 个: %s' % (len(uvs_pairs), [hex(c) for c, _ in uvs_pairs[:12]]), flush=True)
    merged['cmap'] = new_cmap

    # ---- 彩色数据：COLR 矢量 或 CBDT 位图
    if 'COLR' in emoji:
        merged['COLR'] = emoji['COLR']
        merged['CPAL'] = emoji['CPAL']
    if 'CBDT' in emoji:
        merged['CBDT'] = emoji['CBDT']
        merged['CBLC'] = emoji['CBLC']

    # ---- GSUB：base 的保留，追加 emoji 的 ccmp（ZWJ/键帽/国旗序列）
    if 'GSUB' in emoji and 'GSUB' in merged:
        bg = merged['GSUB'].table
        eg = emoji['GSUB'].table
        # emoji 连字里的首字符如果是被拉丁占用的码位（数字/#/* 等），要改写到合并字体实际用的字形，
        # 否则 0031 FE0F 20E3 这种键帽序列在整形时首字符是拉丁的 'one'，连字匹配不上。
        swap = {}
        for cp, gname in emoji.getBestCmap().items():
            cur = cmap.get(cp)
            if cur and not str(cur).startswith('em.') and cur != gname:
                swap[gname] = cur
        fixed = 0
        for lk in eg.LookupList.Lookup:
            if lk.LookupType != 4:
                continue
            for st in lk.SubTable:
                new_ligs = {}
                for first, ligs in st.ligatures.items():
                    nf = swap.get(first, first)
                    for l in ligs:
                        l.Component = [swap.get(c, c) for c in l.Component]
                    new_ligs[nf] = new_ligs.get(nf, []) + ligs
                    if nf != first:
                        fixed += 1
                st.ligatures = new_ligs
        if swap:
            print('    连字首字符改写 %d 处 (%d 个码位被拉丁占用)' % (fixed, len(swap)), flush=True)
        off = len(bg.LookupList.Lookup)
        bg.LookupList.Lookup.extend(eg.LookupList.Lookup)
        bg.LookupList.LookupCount = len(bg.LookupList.Lookup)
        idx = list(range(off, len(bg.LookupList.Lookup)))
        for fr in bg.FeatureList.FeatureRecord:
            if fr.FeatureTag == 'ccmp':
                fr.Feature.LookupListIndex = list(fr.Feature.LookupListIndex) + idx
                fr.Feature.LookupCount = len(fr.Feature.LookupListIndex)
    elif 'GSUB' in emoji:
        merged['GSUB'] = emoji['GSUB']

    # ---- head / maxp / hhea / post
    merged['head'].indexToLocFormat = 1
    merged['head'].macStyle = meta['mac']
    merged['head'].unitsPerEm = UPEM
    merged['maxp'].tableVersion = 0x00010000
    merged['maxp'].numGlyphs = len(order)
    merged['hhea'].recalc(merged)
    merged['post'].formatType = 2.0
    os2 = merged['OS/2']
    os2.usWeightClass = meta['weight']
    os2.fsSelection = meta['fs']
    # Nerd Fonts 的 Propo 源沿用了上游 mono 的 PANOSE，比例族要改回 2（proportional）
    os2.panose.bProportion = 9 if latin_variant == 'mono' else 2

    # ---- name
    fam = args.family
    full = f'{fam} {meta["sub"]}'
    ps = f'{fam.replace(" ", "")}-{meta["sub"]}'
    copyright_str = (
        'Code New Roman: \u00a9 2014 Sam Radian. | '
        'LXGW WenKai: Copyright 2021-2026 LXGW (https://github.com/lxgw/LxgwWenKai), '
        'Copyright 2020 The Klee Project Authors (https://github.com/fontworks-fonts/Klee). | '
        'Emoji artwork: Twemoji, Copyright 2020 Twitter, Inc and other contributors.')
    license_str = (
        'Code New Roman: SIL Open Font License 1.1 (http://scripts.sil.org/OFL). '
        'LXGW WenKai (incl. Klee parts): SIL Open Font License 1.1 '
        '(https://openfontlicense.org). '
        'Emoji graphics: Twemoji, licensed CC-BY 4.0 '
        '(https://creativecommons.org/licenses/by/4.0/). '
        'Nerd Fonts patching (icons): Nerd Fonts 3.4.0, MIT License.')
    nf_tag = 'CNR-NF-Mono' if latin_variant == 'mono' else 'CNR-NF-Propo'
    version_detail = f'{nf_tag} 2.00 Nerd Fonts 3.4.0 + LXGW WenKai Mono 1.522 + Twemoji 0.7.0'
    version_str = f'{ps};{args.version};{version_detail}'        # nameID 3: 唯一标识（含组成版本）
    version_name = f'Version {args.version};{version_detail}'    # nameID 5: 版本字符串（fc-scan 显示的就是它）
    nt = merged['name']
    for nid, val in ((1, fam), (2, meta['sub']), (3, version_str), (4, full), (5, version_name),
                     (6, ps), (16, fam), (17, meta['sub']),
                     (0, copyright_str), (13, license_str), (14, 'https://openfontlicense.org')):
        nt.setName(val, nid, 3, 1, 0x409)
        nt.setName(val, nid, 1, 0, 0)
    trademark = nt.getDebugName(7)
    if trademark:                          # 保留 Code New Roman 的商标声明
        nt.setName(trademark, 7, 3, 1, 0x409)
        nt.setName(trademark, 7, 1, 0, 0)

    merged.sfntVersion = '\x00\x01\x00\x00'
    merged['head'].created = SOURCE_DATE
    merged['head'].modified = SOURCE_DATE
    try:
        merged['maxp'].recalc(merged)
    except Exception as e:
        print('maxp.recalc skipped:', e)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    merged.save(args.out)
    print('saved', args.out, os.path.getsize(args.out) // 1024, 'KB', flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('parts')
    p.add_argument('--partdir', default='/tmp/fw/parts')
    p.add_argument('--sources', default='/tmp/fw/src')
    p.add_argument('--extra-emoji', action='store_true')
    p.set_defaults(func=do_parts)
    m = sub.add_parser('merge')
    m.add_argument('--partdir', default='/tmp/fw/parts')
    m.add_argument('--style', choices=list(STYLE_SPEC), required=True)
    m.add_argument('--out', required=True)
    m.add_argument('--family', default='CodeNewRoman WenKai')
    m.add_argument('--latin', choices=['mono', 'propo'], default='mono')
    m.add_argument('--version', default='1.000')
    m.add_argument('--thin-strength', type=int, default=17)
    m.add_argument('--emoji', default='twemoji')           # parts/emoji-<name>.ttf
    m.add_argument('--cjk-budget', type=int, default=38500)
    m.set_defaults(func=merge_style)
    args = ap.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
