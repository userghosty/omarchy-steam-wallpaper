#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
qt=${QT_BIN:-/usr/lib/qt6/bin}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/tests"
cp tests/tst_*.qml "$tmp/tests/"
ln -s "$PWD/ui" "$tmp/ui"
for file in BarWidget.qml Controller.qml shell.qml wallpaper.qml Commons/*.qml Ui/*.qml ui/components/*.qml tests/tst_*.qml; do
  "$qt/qmlformat" "$file" >/dev/null
done
ffmpeg -v error -f lavfi -i testsrc2=size=128x72:rate=12:duration=2 \
  -c:v libx264 "$tmp/tests/sample.mp4" -c:v gif "$tmp/tests/preview.gif"
QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software "$qt/qmltestrunner" -input "$tmp/tests"
