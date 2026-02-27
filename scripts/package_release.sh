#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VERSION_FILE="$ROOT_DIR/VERSION"
DIST_DIR="$ROOT_DIR/dist"
TMP_DIR="$DIST_DIR/release_tmp"

if [[ ! -f "$VERSION_FILE" ]]; then
  echo "VERSION file not found: $VERSION_FILE" >&2
  exit 1
fi

VERSION="$(tr -d '[:space:]' < "$VERSION_FILE")"
PKG_NAME="okki-lead-scorer-skill-v${VERSION}"
PKG_DIR="$TMP_DIR/$PKG_NAME"
ZIP_PATH="$DIST_DIR/${PKG_NAME}.zip"

rm -rf "$TMP_DIR"
mkdir -p "$PKG_DIR" "$DIST_DIR"

cp "$ROOT_DIR/README.md" "$PKG_DIR/"
cp "$ROOT_DIR/CHANGELOG.md" "$PKG_DIR/"
cp "$ROOT_DIR/VERSION" "$PKG_DIR/"
cp "$ROOT_DIR/okki_lead_scorer.py" "$PKG_DIR/"
cp "$ROOT_DIR/score_okki_crm_potential.py" "$PKG_DIR/"

mkdir -p "$PKG_DIR/skills"
cp -R "$ROOT_DIR/skills/okki-lead-scorer" "$PKG_DIR/skills/"

mkdir -p "$PKG_DIR/templates"
cp -R "$ROOT_DIR/templates/"* "$PKG_DIR/templates/"

mkdir -p "$PKG_DIR/examples"
cp -R "$ROOT_DIR/examples/"* "$PKG_DIR/examples/"

(cd "$TMP_DIR" && zip -r "$ZIP_PATH" "$PKG_NAME" >/dev/null)

echo "release_package: $ZIP_PATH"
