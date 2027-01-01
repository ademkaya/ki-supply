#!/bin/sh
# ki-supply Linux kurulumu / installer:  sh install.sh [--yes]
# Python 3.10+ yoksa (ya da venv kuramıyorsa) sorup indirir. sudo istemez, sistem Python'ına dokunmaz.
# Kurulum: ~/.local/share/ki-supply/app   Komutlar: ~/.local/bin
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
APP="$HOME/.local/share/ki-supply/app"
BIN="$HOME/.local/bin"

case "${LC_ALL:-${LANG:-}}" in tr*) TR=1 ;; *) TR=0 ;; esac
say() { if [ "$TR" = 1 ]; then echo "$1"; else echo "$2"; fi; }

# Depodan çalıştırılıyorsa o klasördeki sürüm, tek başına indirildiyse PyPI sürümü kurulur
if grep -qs '^name = "ki-supply"' "$HERE/pyproject.toml"; then SOURCE="$HERE"; else SOURCE="ki-supply"; fi

PY=""
if command -v python3 >/dev/null 2>&1 &&
   python3 -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
    PY=python3
fi

if [ -n "$PY" ]; then
    say "ki-supply ve gerekli paketler indirilecek (yaklaşık 50 MB)." "ki-supply and its packages will be downloaded (about 50 MB)."
else
    say "Kullanılabilir Python 3.10+ bulunamadı." "No usable Python 3.10+ was found."
    say "Python, ki-supply ve gerekli paketler indirilecek (yaklaşık 100 MB)." "Python, ki-supply and its packages will be downloaded (about 100 MB)."
fi

if [ "${1:-}" != "--yes" ]; then
    if [ "$TR" = 1 ]; then printf 'Gerekli dosyalar indirilsin mi? [e/H] '; else printf 'Download the required files? [y/N] '; fi
    answer=""
    read -r answer || true
    case "$answer" in
        [eEyY]*) ;;
        *) echo; say "İptal edildi; hiçbir şey indirilmedi." "Cancelled; nothing was downloaded."; exit 1 ;;
    esac
fi

fetch() {   # fetch URL DOSYA
    if command -v curl >/dev/null 2>&1; then curl -fL --retry 3 -o "$2" "$1"
    elif command -v wget >/dev/null 2>&1; then wget -O "$2" "$1"
    else say "curl ya da wget gerekli: sudo apt install curl" "curl or wget is required: sudo apt install curl" >&2; exit 1; fi
}

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

if [ -n "$PY" ]; then
    rm -rf "$APP/venv"
    mkdir -p "$APP"
    "$PY" -m venv "$APP/venv"
    "$APP/venv/bin/pip" install --no-cache-dir "$SOURCE"
else
    # uv (astral-sh/uv): kendi Python'ını indirebilen tek dosyalık kurucu
    case "$(uname -m)" in
        x86_64) arch=x86_64 ;;
        aarch64) arch=aarch64 ;;
        *) say "Desteklenmeyen işlemci: $(uname -m)" "Unsupported processor: $(uname -m)" >&2; exit 1 ;;
    esac
    name="uv-$arch-unknown-linux-gnu"
    url="https://github.com/astral-sh/uv/releases/latest/download/$name.tar.gz"
    fetch "$url" "$TMP/$name.tar.gz"
    fetch "$url.sha256" "$TMP/$name.tar.gz.sha256"
    (cd "$TMP" && sha256sum -c "$name.tar.gz.sha256")
    tar -xzf "$TMP/$name.tar.gz" -C "$TMP"
    uv="$TMP/$name/uv"
    rm -rf "$APP/venv"
    mkdir -p "$APP"
    export UV_PYTHON_INSTALL_DIR="$APP/python" UV_CACHE_DIR="$TMP/cache"
    "$uv" venv --managed-python --python 3.12 "$APP/venv"
    VIRTUAL_ENV="$APP/venv" "$uv" pip install "$SOURCE"
fi

mkdir -p "$BIN"
for cmd in ki-supply ki-supply-cli ki-supply-mcp; do
    link="$BIN/$cmd"
    # başka bir yoldan (pipx vb.) kurulmuş komutun üstüne yazılmaz
    if [ -e "$link" ] || [ -L "$link" ]; then
        case "$(readlink "$link" || true)" in
            "$APP"/*) ;;
            *) say "Atlandı, zaten var: $link" "Skipped, already exists: $link"; continue ;;
        esac
    fi
    ln -sfn "$APP/venv/bin/$cmd" "$link"
done

say "Kuruldu. Çalıştırmak için: $APP/venv/bin/ki-supply" "Installed. Run: $APP/venv/bin/ki-supply"
