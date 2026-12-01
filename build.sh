#!/usr/bin/env bash
# 一键构建 CodeNewRoman WenKai 字体族:
#   等宽族   CodeNewRoman WenKai Mono  ← 拉丁用 Nerd Fonts Mono 源，缩到 1024/2048 半格网格
#   比例族   CodeNewRoman WenKai       ← 拉丁用 Nerd Fonts Propo 源，保持原生比例宽度
# 两族各 6 个面（Light/Regular/Bold × 直立/倾斜），都含 汉字/假名/谚文/注音。
# 不含 emoji：彩色 emoji 跨平台差异大且吃满 maxp.numGlyphs，交给系统 emoji 字体 fallback。
#
# 三层目录：src/original/ 原始下载 → src/middle/ 中间产物 → src/final/ 最终字体。
#
# 用法: ./build.sh [选项]
#   -o, --out DIR      输出目录（默认 <repo>/src/final）
#   --styles LIST      只构建这些面，逗号分隔
#                      （默认 Light,Regular,Bold,LightItalic,Italic,BoldItalic）
#   --families LIST    只构建这些族，逗号分隔 mono,propo（默认两个都建）
#   --budget N         CJK 字形预算，越大汉字覆盖越全、体积越大（默认 52000 = 全收）
#   --version V        写入字体的版本号（默认取 git tag，取不到则 1.0.0）
#   --install          构建后安装到 --install-dir 并刷新 fontconfig
#   --install-dir DIR  安装目录（默认 ~/.local/share/fonts/CodeNewRomanWenKai）
#   --skip-original    跳过源字体校验/下载（src/original/ 已就绪时用）
#   --skip-middle      复用已有 src/middle/，不重新生成中间产物
#   --no-zip           不打包发布用 zip
#   --no-check         跳过 check_font.py 产物校验
#   -h, --help         显示本帮助
#
# 依赖: python3(>=3.9)、bash、curl、tar(需 xz)、sha256sum；--install 还需要 fontconfig
set -euo pipefail

SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$SELF_DIR/src/final"
STYLES_CSV="Light,Regular,Bold,LightItalic,Italic,BoldItalic"
FAMILIES_CSV="mono,propo"
BUDGET=52000
VERSION=""
INSTALL=0
INSTALL_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/fonts/CodeNewRomanWenKai"
SKIP_ORIGINAL=0
SKIP_MIDDLE=0
MAKE_ZIP=1
DO_CHECK=1

usage() { sed -n '2,25p' "$0"; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    -o|--out) OUT="${2:?--out 需要一个目录参数}"; shift ;;
    --styles) STYLES_CSV="${2:?--styles 需要一个列表参数}"; shift ;;
    --families) FAMILIES_CSV="${2:?--families 需要一个列表参数}"; shift ;;
    --budget) BUDGET="${2:?--budget 需要一个数字参数}"; shift ;;
    --version) VERSION="${2:?--version 需要一个版本号}"; shift ;;
    --install) INSTALL=1 ;;
    --install-dir) INSTALL_DIR="${2:?--install-dir 需要一个目录参数}"; shift ;;
    --skip-original) SKIP_ORIGINAL=1 ;;
    --skip-middle) SKIP_MIDDLE=1 ;;
    --no-zip) MAKE_ZIP=0 ;;
    --no-check) DO_CHECK=0 ;;
    -h|--help) usage 0 ;;
    *) echo "未知参数: $1" >&2; usage 2 ;;
  esac
  shift
done

IFS=',' read -r -a STYLES <<<"$STYLES_CSV"
IFS=',' read -r -a FAMILIES <<<"$FAMILIES_CSV"
for s in "${STYLES[@]}"; do
  case "$s" in
    Light|Regular|Bold|LightItalic|Italic|BoldItalic) ;;
    *) echo "未知字重: $s（可选 Light/Regular/Bold/LightItalic/Italic/BoldItalic）" >&2; exit 2 ;;
  esac
done
for f in "${FAMILIES[@]}"; do
  case "$f" in
    mono|propo) ;;
    *) echo "未知族: $f（可选 mono/propo）" >&2; exit 2 ;;
  esac
done
case "$BUDGET" in
  ''|*[!0-9]*) echo "--budget 需要正整数: $BUDGET" >&2; exit 2 ;;
esac

# ---------------------------------------------------------------- 版本号
if [ -z "$VERSION" ]; then
  VERSION="$(git -C "$SELF_DIR" describe --tags --abbrev=0 2>/dev/null || true)"
  VERSION="${VERSION#v}"
fi
VERSION="${VERSION:-1.0.0}"

# ---------------------------------------------------------------- Python 环境
PY="$SELF_DIR/.venv/bin/python"
if ! "$PY" -c 'import fontTools' >/dev/null 2>&1; then
  if command -v python3 >/dev/null 2>&1 && python3 -c 'import fontTools' >/dev/null 2>&1; then
    PY="$(command -v python3)"
  else
    echo "== 准备 Python 环境（.venv + fontTools）"
    rm -rf "$SELF_DIR/.venv"
    python3 -m venv "$SELF_DIR/.venv"
    "$SELF_DIR/.venv/bin/pip" install -q --upgrade pip
    "$SELF_DIR/.venv/bin/pip" install -q -r "$SELF_DIR/requirements.txt"
  fi
fi

# ---------------------------------------------------------------- 源字体
if [ "$SKIP_ORIGINAL" = 0 ]; then
  "$SELF_DIR/fetch-sources.sh" --check >/dev/null 2>&1 || "$SELF_DIR/fetch-sources.sh"
fi

# ---------------------------------------------------------------- 中间产物
if [ "$SKIP_MIDDLE" = 0 ]; then
  echo "== 生成中间产物 src/middle/（转曲 + 补字重/斜体）"
  "$PY" "$SELF_DIR/build_font.py" middle \
    --origdir "$SELF_DIR/src/original" --middledir "$SELF_DIR/src/middle"
fi

# ---------------------------------------------------------------- 合并
mkdir -p "$OUT"
BUILT=()
for fam in "${FAMILIES[@]}"; do
  case "$fam" in
    mono) FAMILY_NAME="CodeNewRoman WenKai Mono"; SUFFIX="CodeNewRomanWenKaiMono" ;;
    propo) FAMILY_NAME="CodeNewRoman WenKai"; SUFFIX="CodeNewRomanWenKai" ;;
  esac
  for style in "${STYLES[@]}"; do
    out="$OUT/$SUFFIX-$style.ttf"
    echo "== 合并 $FAMILY_NAME $style -> $out"
    "$PY" "$SELF_DIR/build_font.py" merge \
      --middledir "$SELF_DIR/src/middle" \
      --style "$style" --latin "$fam" --family "$FAMILY_NAME" \
      --cjk-budget "$BUDGET" --version "$VERSION" --out "$out"
    if [ "$DO_CHECK" = 1 ]; then
      "$PY" "$SELF_DIR/check_font.py" "$out" \
        --family "$FAMILY_NAME" --style "$style" --latin "$fam" --version "$VERSION"
    fi
    BUILT+=("$out")
  done
done

# ---------------------------------------------------------------- 打包
ZIP="$OUT/CodeNewRomanWenKai-$VERSION.zip"
if [ "$MAKE_ZIP" = 1 ]; then
  rm -f "$ZIP"
  # 用 Python 的 zipfile 而不是 zip 命令：少一个外部依赖，且所有平台行为一致。
  # 压缩包里带上字体许可文件 —— OFL 要求分发时随附许可证全文。
  # 只打包本次构建出的面（$OUT 里可能还有上一次构建的旧文件）
  "$PY" - "$ZIP" "${BUILT[@]}" "$SELF_DIR/LICENSE-OFL.txt" "$SELF_DIR/ATTRIBUTION.md" <<'PY'
import sys
import zipfile

zpath, files = sys.argv[1], sys.argv[2:]
with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for path in files:
        z.write(path, path.rsplit('/', 1)[-1])
print(f'== 打包 {zpath}（{len(files)} 个文件）')
PY
fi

# ---------------------------------------------------------------- 安装
if [ "$INSTALL" = 1 ]; then
  mkdir -p "$INSTALL_DIR"
  cp "${BUILT[@]}" "$INSTALL_DIR/"
  if command -v fc-cache >/dev/null 2>&1; then
    fc-cache -f "$INSTALL_DIR" >/dev/null
  fi
  echo "== 已安装到 $INSTALL_DIR（字体族: CodeNewRoman WenKai / CodeNewRoman WenKai Mono）"
fi

# ---------------------------------------------------------------- 汇总
echo
echo "产物（版本 $VERSION，CJK 预算 $BUDGET）:"
for f in "${BUILT[@]}"; do
  printf '  %s  %s KB\n' "$(basename "$f")" "$(( $(wc -c <"$f") / 1024 ))"
done
if [ "$MAKE_ZIP" = 1 ] && [ -f "$ZIP" ]; then
  printf '  %s  %s KB\n' "$(basename "$ZIP")" "$(( $(wc -c <"$ZIP") / 1024 ))"
fi
