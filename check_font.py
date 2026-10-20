#!/usr/bin/env python3
"""产物自检：把 build.sh 生成的字体验一遍关键不变量，任何一条不满足即非零退出。

CI 和本地构建都跑它，用来挡住“构建过程没报错、字体其实是坏的”这种情况：
字形前缀/表引用错位、cmap 丢码位、等宽网格被破坏、字重/斜体没生效、命名与构建参数不符。

用法:
  ./check_font.py src/final/CodeNewRomanWenKaiMono-Regular.ttf \
      --family "CodeNewRoman WenKai Mono" --style Regular --latin mono --version 1.0.0
"""
import argparse
import sys

from fontTools.ttLib import TTFont

from build_font import SOURCE_DATE, STYLE_META

# 必须存在的码位：ASCII、Nerd Fonts 图标(PUA)、汉字、假名、注音、谚文、自绘圆头
REQUIRED_CODEPOINTS = [
    (0x41, 'A'), (0x7E, '~'), (0xE0B0, 'Nerd Fonts powerline 分支'),
    (0x4E00, '汉字'), (0x3042, '平假名'), (0x3105, '注音'), (0xAC00, '谚文'),
    (0x25D6, '自绘左半圆'), (0x25D7, '自绘右半圆'),
]

# 笔画宽度探针：拉丁在 `l` 的 40% 高度横切；中文在 `一` 的 50% 水平位置竖切（量横笔厚度）
#   中文不用 `十`：字号一改、横笔的上下位置就变，同一个 y 高度可能切到横笔、也可能完全切空
#   （Medium 为基的 Bold 在 0.2em 处一根墨条都切不到）；`一` 的厚度却与字体几何无关。
#   竖切给的是笔画真实厚度，斜体的 shear 不改 y，所以也适用。
STEM_PROBES = {'latin': (0x6C, 0.4), 'cjk': (0x4E00, 0.5)}
# 实测标定值（upem 2048）。两族拉丁源不同宽：Mono 源 l=1126/2048、Propo 源原生更宽；
# 中文两族同一份文楷轮廓，取值相同。Bold 的文楷= Medium + 19（笔画 +38）。
STEM_EXPECT = {
    'mono': {
        'Light':       {'latin': (116, 133), 'cjk': (104, 119)},
        'Regular':     {'latin': (150, 166), 'cjk': (125, 140)},
        'Bold':        {'latin': (226, 242), 'cjk': (187, 203)},
        'LightItalic': {'latin': (120, 137), 'cjk': (103, 118)},
        'Italic':      {'latin': (155, 172), 'cjk': (124, 139)},
        'BoldItalic':  {'latin': (226, 242), 'cjk': (185, 201)},
    },
    'propo': {
        'Light':       {'latin': (132, 149), 'cjk': (104, 119)},
        'Regular':     {'latin': (166, 182), 'cjk': (125, 140)},
        'Bold':        {'latin': (249, 265), 'cjk': (187, 203)},
        'LightItalic': {'latin': (137, 154), 'cjk': (103, 118)},
        'Italic':      {'latin': (172, 189), 'cjk': (124, 139)},
        'BoldItalic':  {'latin': (243, 260), 'cjk': (185, 201)},
    },
}

failures = []


def check(ok, msg):
    print(('  ok   ' if ok else '  FAIL ') + msg)
    if not ok:
        failures.append(msg)


def stem_width(font, cp, frac, vertical=False):
    """切一刀量笔画厚度，返回所有墨条里最窄的那条。

    vertical=False：在 frac 高度的水平线横切 -> 量竖笔宽度（拉丁 `l`）
    vertical=True ：在 frac 宽度的竖直线竖切 -> 量横笔厚度（中文 `一`）
    """
    gs = font.getGlyphSet()
    gn = font.getBestCmap().get(cp)
    if gn is None:
        return None
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.recordingPen import RecordingPen
    bp = BoundsPen(gs)
    gs[gn].draw(bp)
    if not bp.bounds:
        return None
    x0, y0, x1, y1 = bp.bounds
    cut = (x0 + (x1 - x0) * frac) if vertical else (y0 + (y1 - y0) * frac)
    rp = RecordingPen()
    gs[gn].draw(rp)
    hits = []
    cur = start = None
    for op, args in rp.value:
        if op == 'moveTo':
            cur = start = args[0]
            continue
        if op == 'lineTo':
            segs, nxt = [(cur, args[0])], args[0]
        elif op == 'closePath':
            segs, nxt = ([(cur, start)] if cur and start else []), start
        elif op in ('curveTo', 'qCurveTo'):
            pp = [cur] + [p for p in args if p is not None]
            segs, nxt = list(zip(pp[:-1], pp[1:])), pp[-1]
        else:
            continue
        for a, b in segs:
            lo, hi = (a[0], b[0]) if vertical else (a[1], b[1])
            if (lo <= cut < hi) or (hi <= cut < lo):
                t = (cut - lo) / (hi - lo)
                hits.append(a[1] + t * (b[1] - a[1]) if vertical else a[0] + t * (b[0] - a[0]))
        cur = start if op == 'closePath' else nxt
    hits.sort()
    gaps = [hits[i + 1] - hits[i] for i in range(len(hits) - 1) if hits[i + 1] - hits[i] > 1]
    return min(gaps) if gaps else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('font')
    ap.add_argument('--family', required=True)
    ap.add_argument('--style', required=True, choices=list(STYLE_META))
    ap.add_argument('--latin', choices=['mono', 'propo'], default='mono')
    ap.add_argument('--version', default=None)
    args = ap.parse_args()

    font = TTFont(args.font)
    print(f'== 校验 {args.font}')

    # ---- 基本形态
    check(font.sfntVersion == '\x00\x01\x00\x00', "sfnt 版本是 TrueType（glyf）")
    check('glyf' in font and 'CFF ' not in font, "字形存于 glyf，无遗留 CFF 轮廓")
    check(font['head'].unitsPerEm == 2048, "head.unitsPerEm == 2048")
    check(font['post'].formatType == 2.0, "post 格式 2（保留字形名，GSUB/cmap 引用依赖它）")
    check(font['head'].created == SOURCE_DATE and font['head'].modified == SOURCE_DATE,
          f"head 时间戳固定为 SOURCE_DATE={SOURCE_DATE}（可复现）")
    check('COLR' not in font and 'CPAL' not in font and 'CBDT' not in font,
          "不含彩色表（emoji 交给系统 fallback）")

    # ---- 码位覆盖
    cmap = font.getBestCmap()
    for cp, label in REQUIRED_CODEPOINTS:
        check(cp in cmap, f"cmap 含 U+{cp:04X}（{label}）")

    # ---- 网格：mono 族拉丁 1024（半格）+ CJK 2048（两格）；propo 族拉丁不定宽
    hmtx = font['hmtx']
    row = float(font['hhea'].ascent - font['hhea'].descent + font['hhea'].lineGap)
    if args.latin == 'mono':
        for cp, want, label in ((0x41, 1024, '拉丁'), (0x4E00, 2048, '汉字'),
                                (0x25D6, 1024, '自绘圆头')):
            adv = hmtx[cmap[cp]][0]
            check(adv == want, f"U+{cp:04X}（{label}）步进 {adv} == {want}")
        ascii_adv = {hmtx[cmap[c]][0] for c in range(0x21, 0x7F) if c in cmap}
        check(ascii_adv == {1024}, f"ASCII 步进全部为 1024（实得 {sorted(ascii_adv)}）")
    else:
        adv = hmtx[cmap[0x4E00]][0]
        check(adv == 2048, f"U+4E00（汉字）步进 {adv} == 2048")
        # 比例族的拉丁没被压到 1024/2048 半格；上游 Nerd Fonts 的 Propo Bold/Italic
        # 本身就是等宽副本（只有 Regular 真做了比例化），所以这里不能要求“非常量”
        ascii_adv = {hmtx[cmap[c]][0] for c in range(0x21, 0x7F) if c in cmap}
        check(max(ascii_adv) > 1024,
              f"ASCII 步进保持原生宽度（最大 {max(ascii_adv)} > 1024，实得 {sorted(ascii_adv)}）")

    # ---- 自绘半圆端头：外缘贴格边、高度等于行高（Yazi 之类 TUI 的圆角端头）
    for cp, side in ((0x25D6, 'left'), (0x25D7, 'right')):
        g = font['glyf'][cmap[cp]]
        h = g.yMax - g.yMin
        check(abs(h - row) <= 2, f"U+{cp:04X} 高度 {h} ≈ 行高 {row:g}")
        if side == 'left':
            check(g.xMin == 0, f"U+{cp:04X} 外缘贴左格边（xMin == 0）")
        else:
            check(g.xMax == 1024, f"U+{cp:04X} 外缘贴右格边（xMax == 1024）")

    # ---- 字重：竖笔宽度必须落在该面的标定区间
    for kind, (cp, frac) in STEM_PROBES.items():
        got = stem_width(font, cp, frac, vertical=(kind == 'cjk'))
        lo, hi = STEM_EXPECT[args.latin][args.style][kind]
        check(got is not None and lo <= got <= hi,
              f"{kind} 竖笔宽 {got if got is None else round(got, 1)} ∈ [{lo}, {hi}]（{args.style}）")

    # ---- 字重/斜体的表字段
    meta = STYLE_META[args.style]
    check(font['OS/2'].usWeightClass == meta['weight'],
          f"OS/2.usWeightClass == {meta['weight']}")
    check(font['OS/2'].fsSelection == meta['fs'], f"OS/2.fsSelection == 0x{meta['fs']:02X}")
    check(font['head'].macStyle == meta['mac'], f"head.macStyle == {meta['mac']}")
    italic = 'Italic' in args.style
    check((font['post'].italicAngle != 0) == italic,
          f"post.italicAngle == {font['post'].italicAngle}（{'斜体' if italic else '直立'}）")

    # ---- 字形命名与前缀（合并时靠前缀隔离两套字形）
    order = font.getGlyphOrder()
    check(len(order) > 40000, f"字形总数 {len(order)} > 40000")
    check(any(n.startswith('wk.') for n in order), "文楷字形带 wk. 前缀")
    check(not any(n.startswith('em.') for n in order), "无 emoji 字形（无 em. 前缀）")

    # ---- 命名表
    name = font['name']
    check(name.getDebugName(1) == args.family, f"nameID 1（族名）== {args.family}")
    check(name.getDebugName(2) == args.style, f"nameID 2（字重）== {args.style}")
    check(name.getDebugName(6) == f'{args.family.replace(" ", "")}-{args.style}',
          f"nameID 6（PostScript 名）== {args.family.replace(' ', '')}-{args.style}")
    if args.version:
        for nid, label in ((3, '唯一标识'), (5, '版本字符串')):
            check(args.version in (name.getDebugName(nid) or ''),
                  f"nameID {nid}（{label}）含版本号 {args.version}")
    copyright_str = name.getDebugName(0) or ''
    for who in ('Sam Radian', 'LXGW'):
        check(who in copyright_str, f"nameID 0 保留上游版权声明（{who}）")
    check('SIL Open Font License' in (name.getDebugName(13) or ''), "nameID 13 声明 SIL OFL 1.1")
    panose = font['OS/2'].panose.bProportion
    expect_panose = 9 if args.latin == 'mono' else 2
    check(panose == expect_panose, f"OS/2 PANOSE 比例值 {panose} == {expect_panose}")

    print()
    if failures:
        print(f'校验失败: {len(failures)} 项')
        for f in failures:
            print(f'  - {f}')
        return 1
    print('校验通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
