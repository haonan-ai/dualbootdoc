#!/usr/bin/env bash
set -euo pipefail

# Zero-pip user-local installer for dualbootdoc (~/.local/bin/dualbootdoc)
REPO="haonan-ai/dualbootdoc"
BIN_DIR="${HOME}/.local/bin"
TARGET="${BIN_DIR}/dualbootdoc"
URL="https://github.com/${REPO}/releases/latest/download/dualbootdoc.pyz"

mkdir -p "${BIN_DIR}"
echo "[dualbootdoc] Downloading latest single-file zipapp from ${URL}..."
curl -fsSL "${URL}" -o "${TARGET}.tmp"
chmod +x "${TARGET}.tmp"
mv -f "${TARGET}.tmp" "${TARGET}"

echo "[dualbootdoc] Installed $("${TARGET}" --version) to ${TARGET}"
if [[ ":${PATH}:" != *":${BIN_DIR}:"* ]]; then
  echo "[dualbootdoc] Add ~/.local/bin to your PATH: export PATH=\"\$HOME/.local/bin:\$PATH\""
fi
echo "[dualbootdoc] Try now: dualbootdoc doctor"
