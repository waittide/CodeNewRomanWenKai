#!/usr/bin/env python3
"""产物自检：把 build.sh 生成的字体验一遍关键不变量，任何一条不满足即非零退出。

CI 和本地构建都跑它，用来挡住“构建过程没报错、字体其实是坏的”这种情况：
字形前缀/表引用错位、cmap 丢码位、等宽网格被破坏、彩色表缺失、命名与构建参数不符。

用法:
  ./check_font.py dist/CodeNewRomanWenKaiMono-Regular.ttf \
      --family "CodeNewRoman WenKai Mono" --style Regular --latin mono
"""
import argparse
import sys

from fontTools.ttLib import TTFont

from build_font import SOURCE_DATE

# 必须存在的码位：ASCII、Nerd Fonts 图标(PUA)、汉字、假名、注音、谚文、彩色 emoji、自绘圆头
REQUIRED_CODEPOINTS = [
    (0x41, 'A'), (0x7E, '~'), (0xE0B0, 'Nerd Fonts powerline 分支'),
    (0x4E00, '汉字'), (0x3042, '平假名'), (0x3105, '注音'), (0xAC00, '谚文'),
    (0x1F600, '彩色 emoji'), (0x25D6, '自绘左半圆'), (0x25D7, '自绘右半圆'),
]

failures = []


def check(ok, msg):
    print(('  ok   ' if ok else '  FAIL ') + msg)
    if not ok:
        failures.append(msg)


def colr_base_glyphs(font):
    """COLR 基字形名字集合（兼容 v0 的 ColorLayers 与 v1 的 BaseGlyphList）"""
    # fontTools 用两个不同的类表示：v0 就是表对象本身，v1 是带 .table 的包装
    table = getattr(font['COLR'], 'table', font['COLR'])
    names = set()
    layers = getattr(table, 'ColorLayers', None)
    if layers:
        names |= set(layers.keys())
    bgl = getattr(table, 'BaseGlyphList', None)
    if bgl is not None:
        names |= {rec.BaseGlyph for rec in bgl.BaseGlyphPaintRecord}
    bgra = getattr(table, 'BaseGlyphRecordArray', None)
    if bgra is not None:
        names |= {rec.BaseGlyph for rec in bgra.BaseGlyphRecord}
    return names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('font')
    ap.add_argument('--family', required=True)
    ap.add_argument('--style', required=True)
    ap.add_argument('--latin', choices=['mono', 'propo'], default='mono')
    ap.add_argument('--version', default=None)
    args = ap.parse_args()

    font = TTFont(args.font)
    print(f'== 校验 {args.font}')

    # ---- 基本形态
    check(font.sfntVersion == '\x00\x01\x00\x00', "sfnt 版本是 TrueType（glyf）")
    check('glyf' in font and 'CFF ' not in font, "字形存于 glyf，无遗留 CFF 轮廓")
    check(font['head'].unitsPerEm == 2048, "head.unitsPerEm == 2048")
    check(font['post'].formatType == 2.0, "post 格式 2（保留字形名，COLR/GSUB 引用依赖它）")
    check(font['head'].created == SOURCE_DATE and font['head'].modified == SOURCE_DATE,
          f"head 时间戳固定为 SOURCE_DATE={SOURCE_DATE}（可复现）")

    # ---- 码位覆盖
    cmap = font.getBestCmap()
    for cp, label in REQUIRED_CODEPOINTS:
        check(cp in cmap, f"cmap 含 U+{cp:04X}（{label}）")

    # ---- 等宽网格：拉丁 1024（半格）+ CJK/emoji 2048（两格）
    hmtx = font['hmtx']
    row = float(font['hhea'].ascent - font['hhea'].descent + font['hhea'].lineGap)
    if args.latin == 'mono':
        for cp, want, label in ((0x41, 1024, '拉丁'), (0x4E00, 2048, '汉字'),
                                (0x1F600, 2048, 'emoji'), (0x25D6, 1024, '自绘圆头')):
            adv = hmtx[cmap[cp]][0]
            check(adv == want, f"U+{cp:04X}（{label}）步进 {adv} == {want}")
    else:
        for cp, want, label in ((0x4E00, 2048, '汉字'), (0x1F600, 2048, 'emoji')):
            adv = hmtx[cmap[cp]][0]
            check(adv == want, f"U+{cp:04X}（{label}）步进 {adv} == {want}")

    # ---- 自绘半圆端头：外缘贴格边、高度等于行高（Yazi 之类 TUI 的圆角端头）
    for cp, side in ((0x25D6, 'left'), (0x25D7, 'right')):
        g = font['glyf'][cmap[cp]]
        h = g.yMax - g.yMin
        check(abs(h - row) <= 2, f"U+{cp:04X} 高度 {h} ≈ 行高 {row:g}")
        if side == 'left':
            check(g.xMin == 0, f"U+{cp:04X} 外缘贴左格边（xMin == 0）")
        else:
            check(g.xMax == 1024, f"U+{cp:04X} 外缘贴右格边（xMax == 1024）")

    # ---- 彩色 emoji
    check('COLR' in font and 'CPAL' in font, "含 COLR + CPAL 彩色表")
    if 'CPAL' in font and 'COLR' in font:
        check(font['CPAL'].numPaletteEntries > 0, f"CPAL 调色板项数 {font['CPAL'].numPaletteEntries} > 0")
        bases = colr_base_glyphs(font)
        check(cmap[0x1F600] in bases, "U+1F600 的字形在 COLR 基字形表里")
        check(len(bases) > 3000, f"COLR 基字形数量 {len(bases)} > 3000")

    # ---- emoji 连字（键帽 / ZWJ / 旗帜序列靠 GSUB 的 ccmp 连字）
    lig_count = 0
    if 'GSUB' in font:
        for lk in font['GSUB'].table.LookupList.Lookup:
            if lk.LookupType == 4:
                for st in lk.SubTable:
                    lig_count += sum(len(v) for v in st.ligatures.values())
    check(lig_count > 1000, f"GSUB 连字数量 {lig_count} > 1000（emoji 序列可用）")

    # ---- 字形命名与前缀（合并时靠前缀隔离三套字形）
    order = font.getGlyphOrder()
    check(len(order) > 40000, f"字形总数 {len(order)} > 40000")
    check(any(n.startswith('wk.') for n in order), "文楷字形带 wk. 前缀")
    check(any(n.startswith('em.') for n in order), "emoji 字形带 em. 前缀")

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
    for who in ('Sam Radian', 'LXGW', 'Twemoji'):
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
