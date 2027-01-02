#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
output=${1:-"$root/../Seguimiento Acciones.app"}
mode=${2:-production}
case "$mode" in production|development) ;; *) echo "Modo inválido" >&2; exit 1 ;; esac
if [ -e "$output" ]; then
  echo "El destino ya existe. Elige otro nombre para evitar sobrescribirlo." >&2
  exit 1
fi
cache=$(mktemp -d /tmp/seguimiento-swift.XXXXXX)
trap 'rm -rf "$cache"' EXIT HUP INT TERM
mkdir -p "$output/Contents/MacOS"
mkdir -p "$output/Contents/Resources"
cp "$root/launcher/recursos/$mode.icns" "$output/Contents/Resources/Marca.icns"
swiftc -module-cache-path "$cache" "$root/launcher/main.swift" -o "$output/Contents/MacOS/SeguimientoAcciones" -framework AppKit
cat > "$output/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>SeguimientoAcciones</string>
<key>CFBundleIconFile</key><string>Marca</string>
<key>CFBundleIdentifier</key><string>local.seguimiento.acciones</string>
<key>CFBundleName</key><string>Seguimiento Acciones</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>NSDocumentsFolderUsageDescription</key><string>Seguimiento Acciones necesita leer el proyecto y guardar sus datos locales.</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
/usr/libexec/PlistBuddy -c "Add :SeguimientoMode string $mode" "$output/Contents/Info.plist"
if [ "$mode" = development ]; then
  /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier local.seguimiento.acciones.development" "$output/Contents/Info.plist"
fi
codesign --force --sign - "$output"
echo "Lanzador creado en $output"
