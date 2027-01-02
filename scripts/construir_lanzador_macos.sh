#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mode=${2:-production}
case "$mode" in production|development) ;; *) echo "Modo inválido" >&2; exit 1 ;; esac
if [ "$mode" = development ]; then
  default_output="$root/Seguimiento Portafolio.app"
else
  default_output="$root/../Seguimiento Portafolio.app"
fi
output=${1:-"$default_output"}
if [ -e "$output" ]; then
  echo "El destino ya existe. Elige otro nombre para evitar sobrescribirlo." >&2
  exit 1
fi
cache=$(mktemp -d /tmp/seguimiento-swift.XXXXXX)
trap 'rm -rf "$cache"' EXIT HUP INT TERM
mkdir -p "$output/Contents/MacOS"
mkdir -p "$output/Contents/Resources"
version=$(cat "$root/VERSION")
case "$version" in *[!0-9.]*|'') echo "Versión inválida" >&2; exit 1 ;; esac
icon="Marca-$mode-$version"
cp "$root/launcher/recursos/$mode.icns" "$output/Contents/Resources/$icon.icns"
swiftc -module-cache-path "$cache" "$root/launcher/main.swift" -o "$output/Contents/MacOS/SeguimientoAcciones" -framework AppKit
cat > "$output/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>SeguimientoAcciones</string>
<key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
<key>CFBundleIdentifier</key><string>local.seguimiento.acciones</string>
<key>CFBundleName</key><string>Seguimiento Portafolio</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>NSDocumentsFolderUsageDescription</key><string>Seguimiento Acciones necesita leer el proyecto y guardar sus datos locales.</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
/usr/libexec/PlistBuddy -c "Add :CFBundleIconFile string $icon.icns" "$output/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :CFBundleShortVersionString string $version" "$output/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion $version" "$output/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :CFBundleDisplayName string Seguimiento Portafolio" "$output/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :SeguimientoMode string $mode" "$output/Contents/Info.plist"
if [ "$mode" = development ]; then
  /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier local.seguimiento.acciones.development" "$output/Contents/Info.plist"
fi
codesign --force --sign - "$output"
codesign --verify --strict "$output"
touch "$output"
echo "Lanzador creado en $output"
