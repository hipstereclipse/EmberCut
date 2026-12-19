#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp="$(mktemp -p . .compose-XXXXXXXX)"
trap 'rm -f -- "$tmp"' EXIT
"${CXX:-c++}" -O3 -ffast-math -std=c++17 -fopenmp -Wall -Wextra -Wpedantic -I../.. compose.cpp -o "$tmp"
chmod 755 "$tmp"
mv -- "$tmp" compose
