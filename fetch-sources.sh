#!/usr/bin/env bash
# 下载构建所需的源字体到 src/，并逐个校验 SHA-256。
# 所有版本与哈希都固定在脚本里，保证任何人、任何时间构建出的字体一致。
#
# 用法:
#   ./fetch-sources.sh                  # 只下必需源（拉丁 Nerd Font + 文楷 + Twemoji）
#   ./fetch-sources.sh --check          # 只校验已有文件，不下载（缺文件/哈希不符则报错退出）
#   ./fetch-sources.sh --extra          # 额外下 Noto 彩色 emoji（实验分支 --extra-emoji 用）
#   ./fetch-sources.sh --force          # 忽略已有文件，全部重下
#   ./fetch-sources.sh --dir /tmp/src   # 换目录（默认 <repo>/src）
#
# 依赖: bash、curl、tar（需支持 xz）、sha256sum 或 shasum
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$DIR/src"
EXTRA=0
FORCE=0
CHECK=0

usage() { sed -n '2,13p' "$0"; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1 ;;
    --extra) EXTRA=1 ;;
    --force) FORCE=1 ;;
    --dir) DEST="${2:?--dir 需要一个目录参数}"; shift ;;
    -h|--help) usage 0 ;;
    *) echo "未知参数: $1" >&2; usage 2 ;;
  esac
  shift
done

# ---------------------------------------------------------------- 版本与哈希
NF_VERSION=v3.4.0
NF_ARCHIVE=CodeNewRoman.tar.xz
NF_ARCHIVE_SHA=2db8def7863ea49b6ef69f353988d7e0f73a8646722e5946932740d76eb46b25
NF_BASE="https://github.com/ryanoasis/nerd-fonts/releases/download/$NF_VERSION"
# 归档里的 6 个面（mono=等宽族用，propo=比例族用）；解出后逐个校验
NF_FILES=(
  "CodeNewRomanNerdFontMono-Regular.otf:12a678baf032234d371b228234f9b03e4064726d732151ba4d1c057d9145a363"
  "CodeNewRomanNerdFontMono-Bold.otf:2763941e990233c5d6fc790d759bc31d8aece6adab6dfada4e2e1a1f70a3f6f9"
  "CodeNewRomanNerdFontMono-Italic.otf:938cc447f1ee8a6635aaea762132ee3be1b03e0142373824071fffb2591abd51"
  "CodeNewRomanNerdFontPropo-Regular.otf:78690fdbf39e174e5165be84d8bcf376dbb232f9eb4e2abf05a8773fe06060c8"
  "CodeNewRomanNerdFontPropo-Bold.otf:17cec1bb332c5ce619e283c9e0e5d43a095ae5356327208c5ffab0ed201f964c"
  "CodeNewRomanNerdFontPropo-Italic.otf:95247005c3a92ed10d385ea1fe21edfc1a0d01552feb6c11dd3c75a6557e48c2"
)

WK_VERSION=v1.522
WK_BASE="https://github.com/lxgw/LxgwWenKai/releases/download/$WK_VERSION"
WK_FILES=(
  "LXGWWenKaiMono-Regular.ttf:bc068e4e395c396f2909ffdfac3a3751578b73ed3d64a79c9c31bfa84e43debe"
  "LXGWWenKaiMono-Light.ttf:e4d22716a148d4ee820b9a4f63886a1d52dd68b4fa5826cc5e2dec55977f7930"
  "LXGWWenKaiMono-Medium.ttf:7a674f448b15a1b3df781c3498973d77f71d270788f7f921080c1344e9d739e1"
)

TW_VERSION=v0.7.0
TW_URL="https://github.com/mozilla/twemoji-colr/releases/download/$TW_VERSION/Twemoji.Mozilla.ttf"
TW_FILE=twemoji.ttf
TW_SHA=6d90152ee0d29e82fe2a87793af5aa4b7ad13e6538360889e141e81ed299ee8e

# 实验分支：Noto 彩色 emoji（COLRv1 矢量 / CBDT 位图）。上游只有主干文件、没有版本化资产，
# 所以锚定的是“内容哈希”而非 tag —— 上游一改这里就会校验失败，需人工确认后再更新哈希。
NOTO_BASE=https://raw.githubusercontent.com/googlefonts/noto-emoji/main/fonts
NOTO_COLRV1_SHA=0ae57fe58645638523ba35f388d93739d292539a9acb84df5700c81b1e1a28d2
NOTO_CBDT_SHA=72a635cb3d2f3524c51620cdde406b217204e8a6a06c6a096ff8ed4b5fd6e27b

# ---------------------------------------------------------------- 工具函数
sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

match() { [ -s "$DEST/$1" ] && [ "$(sha256_of "$DEST/$1")" = "$2" ]; }

# fetch <文件名> <url> <sha256>
fetch() {
  local name="$1" url="$2" want="$3" tmp="$DEST/.$1.part" got
  if match "$name" "$want"; then
    printf '  = src/%s\n' "$name"
    return 0
  fi
  if [ "$CHECK" = 1 ]; then
    printf '  缺少或损坏: src/%s\n' "$name" >&2
    return 1
  fi
  printf '  + src/%s <- %s\n' "$name" "$url"
  curl -fL --retry 3 --retry-delay 2 --connect-timeout 20 -o "$tmp" "$url"
  got="$(sha256_of "$tmp")"
  if [ "$got" != "$want" ]; then
    rm -f "$tmp"
    printf '  校验失败: %s\n    期望 %s\n    实得 %s\n' "$name" "$want" "$got" >&2
    return 1
  fi
  mv "$tmp" "$DEST/$name"
}

# fetch_archive_members <url> <归档 sha256> <归档名> <成员...>
fetch_archive_members() {
  local url="$1" want="$2" archive="$3"
  shift 3
  local members=("$@") tmp="$DEST/.$archive" got
  if [ "$CHECK" = 1 ]; then
    printf '  缺少 %s（归档成员: %s）\n' "${members[*]}" "$archive" >&2
    return 1
  fi
  printf '  + %s <- %s\n' "$archive" "$url"
  curl -fL --retry 3 --retry-delay 2 --connect-timeout 20 -o "$tmp" "$url"
  got="$(sha256_of "$tmp")"
  if [ "$got" != "$want" ]; then
    rm -f "$tmp"
    printf '  校验失败: %s\n    期望 %s\n    实得 %s\n' "$archive" "$want" "$got" >&2
    return 1
  fi
  rm -f "${members[@]/#/$DEST/}"
  tar -xJf "$tmp" -C "$DEST" -- "${members[@]}"
  rm -f "$tmp"
}

mkdir -p "$DEST"

echo "== 拉丁: Nerd Fonts CodeNewRoman $NF_VERSION (SIL OFL 1.1)"
need_archive=0
for entry in "${NF_FILES[@]}"; do
  if [ "$FORCE" = 1 ] || ! match "${entry%%:*}" "${entry#*:}"; then need_archive=1; fi
done
if [ "$need_archive" = 1 ]; then
  fetch_archive_members "$NF_BASE/$NF_ARCHIVE" "$NF_ARCHIVE_SHA" "$NF_ARCHIVE" \
    "${NF_FILES[@]%%:*}"
fi
for entry in "${NF_FILES[@]}"; do
  f="${entry%%:*}"
  if ! match "$f" "${entry#*:}"; then
    printf '  校验失败: src/%s 与上游 %s 不一致，请检查上游是否重发了资产\n' "$f" "$NF_VERSION" >&2
    exit 1
  fi
done

echo "== 中文: LXGW WenKai Mono $WK_VERSION (SIL OFL 1.1)"
for entry in "${WK_FILES[@]}"; do
  f="${entry%%:*}"
  fetch "$f" "$WK_BASE/$f" "${entry#*:}"
done

echo "== emoji: Twemoji Mozilla $TW_VERSION (图形 CC-BY 4.0)"
fetch "$TW_FILE" "$TW_URL" "$TW_SHA"

if [ "$EXTRA" = 1 ]; then
  echo "== [实验] Noto Color Emoji (SIL OFL 1.1, 上游主干)"
  fetch noto-colrv1.ttf "$NOTO_BASE/Noto-COLRv1.ttf" "$NOTO_COLRV1_SHA"
  fetch NotoColorEmoji.ttf "$NOTO_BASE/NotoColorEmoji.ttf" "$NOTO_CBDT_SHA"
fi

if [ "$CHECK" = 1 ]; then
  echo "源字体校验通过 -> $DEST"
else
  echo "源字体就绪 -> $DEST"
fi
