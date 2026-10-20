#!/usr/bin/env bash
# 下载构建所需的原始字体到 src/original/，并逐个校验 SHA-256。
# 所有版本与哈希都固定在脚本里，保证任何人、任何时间构建出的字体一致。
#
# 用法:
#   ./fetch-sources.sh                  # 下载到 src/original/
#   ./fetch-sources.sh --check          # 只校验已有文件，不下载（缺文件/哈希不符则报错退出）
#   ./fetch-sources.sh --force          # 忽略已有文件，全部重下
#   ./fetch-sources.sh --dir DIR        # 换目录（默认 <repo>/src/original）
#
# 依赖: bash、curl、tar（需支持 xz）、sha256sum 或 shasum
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$DIR/src/original"
FORCE=0
CHECK=0

usage() { sed -n '2,11p' "$0"; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1 ;;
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
# 归档里的 6 个面：Mono -> codenewroman_mono/，Propo -> codenewroman/
NF_FILES=(
  "CodeNewRomanNerdFontMono-Regular.otf:12a678baf032234d371b228234f9b03e4064726d732151ba4d1c057d9145a363:codenewroman_mono"
  "CodeNewRomanNerdFontMono-Bold.otf:2763941e990233c5d6fc790d759bc31d8aece6adab6dfada4e2e1a1f70a3f6f9:codenewroman_mono"
  "CodeNewRomanNerdFontMono-Italic.otf:938cc447f1ee8a6635aaea762132ee3be1b03e0142373824071fffb2591abd51:codenewroman_mono"
  "CodeNewRomanNerdFontPropo-Regular.otf:78690fdbf39e174e5165be84d8bcf376dbb232f9eb4e2abf05a8773fe06060c8:codenewroman"
  "CodeNewRomanNerdFontPropo-Bold.otf:17cec1bb332c5ce619e283c9e0e5d43a095ae5356327208c5ffab0ed201f964c:codenewroman"
  "CodeNewRomanNerdFontPropo-Italic.otf:95247005c3a92ed10d385ea1fe21edfc1a0d01552feb6c11dd3c75a6557e48c2:codenewroman"
)

WK_VERSION=v1.522
WK_BASE="https://github.com/lxgw/LxgwWenKai/releases/download/$WK_VERSION"
# 前 3 个 -> lxgw_mono/，后 3 个 -> lxgw/（比例版字形，不是 Mono 版改名）
WK_FILES=(
  "LXGWWenKaiMono-Regular.ttf:bc068e4e395c396f2909ffdfac3a3751578b73ed3d64a79c9c31bfa84e43debe:lxgw_mono"
  "LXGWWenKaiMono-Light.ttf:e4d22716a148d4ee820b9a4f63886a1d52dd68b4fa5826cc5e2dec55977f7930:lxgw_mono"
  "LXGWWenKaiMono-Medium.ttf:7a674f448b15a1b3df781c3498973d77f71d270788f7f921080c1344e9d739e1:lxgw_mono"
  "LXGWWenKai-Regular.ttf:39ad71264b588165b469e35e6afb162a378dacd1f95348160240ba9038ac3009:lxgw"
  "LXGWWenKai-Light.ttf:526ec70cbb0118e871d481f8179e03ff045f0e4d72d080dcca87950c4ab27cca:lxgw"
  "LXGWWenKai-Medium.ttf:d4bdeb38a39151d74d084cba5090f8cb7d20bf83eedb78c35939ae70b9f4e3f6:lxgw"
)

# ---------------------------------------------------------------- 工具函数
sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

match() { [ -s "$DEST/$3/$1" ] && [ "$(sha256_of "$DEST/$3/$1")" = "$2" ]; }

# fetch <文件名> <sha256> <子目录> <url>
fetch() {
  local name="$1" want="$2" sub="$3" url="$4" got
  local tmp="$DEST/.$name.part"
  mkdir -p "$DEST/$sub"
  if match "$name" "$want" "$sub"; then
    printf '  = src/original/%s/%s\n' "$sub" "$name"
    return 0
  fi
  if [ "$CHECK" = 1 ]; then
    printf '  缺少或损坏: src/original/%s/%s\n' "$sub" "$name" >&2
    return 1
  fi
  printf '  + src/original/%s/%s <- %s\n' "$sub" "$name" "$url"
  curl -fL --retry 3 --retry-delay 2 --connect-timeout 20 -o "$tmp" "$url"
  got="$(sha256_of "$tmp")"
  if [ "$got" != "$want" ]; then
    rm -f "$tmp"
    printf '  校验失败: %s\n    期望 %s\n    实得 %s\n' "$name" "$want" "$got" >&2
    return 1
  fi
  mv "$tmp" "$DEST/$sub/$name"
}

# fetch_archive_members <url> <归档 sha256> <归档名> <成员:sha:子目录...>
fetch_archive_members() {
  local url="$1" want="$2" archive="$3"
  shift 3
  local entries=("$@") members=() tmp="$DEST/.$archive" got entry
  for entry in "${entries[@]}"; do members+=("$(cut -d: -f1 <<<"$entry")"); done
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
  # 解到临时目录再按成员分派到各子目录（归档本身是平铺的）
  local stage="$DEST/.stage.$$"
  rm -rf "$stage"; mkdir -p "$stage"
  tar -xJf "$tmp" -C "$stage" -- "${members[@]}"
  for entry in "${entries[@]}"; do
    local f sha sub
    f="$(cut -d: -f1 <<<"$entry")"
    sha="$(cut -d: -f2 <<<"$entry")"
    sub="$(cut -d: -f3 <<<"$entry")"
    mkdir -p "$DEST/$sub"
    mv "$stage/$f" "$DEST/$sub/$f"
    if [ "$(sha256_of "$DEST/$sub/$f")" != "$sha" ]; then
      rm -rf "$stage" "$tmp"
      printf '  校验失败: src/original/%s/%s 与上游 %s 不一致，请检查上游是否重发了资产\n' \
        "$sub" "$f" "$NF_VERSION" >&2
      exit 1
    fi
  done
  rm -rf "$stage" "$tmp"
}

mkdir -p "$DEST"

echo "== 拉丁: Nerd Fonts CodeNewRoman $NF_VERSION (SIL OFL 1.1)"
need_archive=0
for entry in "${NF_FILES[@]}"; do
  if [ "$FORCE" = 1 ] || ! match "$(cut -d: -f1 <<<"$entry")" "$(cut -d: -f2 <<<"$entry")" \
      "$(cut -d: -f3 <<<"$entry")"; then need_archive=1; fi
done
if [ "$need_archive" = 1 ]; then
  fetch_archive_members "$NF_BASE/$NF_ARCHIVE" "$NF_ARCHIVE_SHA" "$NF_ARCHIVE" "${NF_FILES[@]}"
fi
for entry in "${NF_FILES[@]}"; do
  if ! match "$(cut -d: -f1 <<<"$entry")" "$(cut -d: -f2 <<<"$entry")" "$(cut -d: -f3 <<<"$entry")"; then
    printf '  校验失败: %s 与上游 %s 不一致，请检查上游是否重发了资产\n' \
      "$(cut -d: -f1 <<<"$entry")" "$NF_VERSION" >&2
    exit 1
  fi
done

echo "== 中文: LXGW WenKai $WK_VERSION（Mono + 比例两套，SIL OFL 1.1）"
for entry in "${WK_FILES[@]}"; do
  f="$(cut -d: -f1 <<<"$entry")"
  fetch "$f" "$(cut -d: -f2 <<<"$entry")" "$(cut -d: -f3 <<<"$entry")" "$WK_BASE/$f"
done

if [ "$CHECK" = 1 ]; then
  echo "源字体校验通过 -> $DEST"
else
  echo "源字体就绪 -> $DEST"
fi
