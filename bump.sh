#!/bin/sh
# Bump the version: ./bump.sh [major|minor|patch]   (default patch)
# version.txt is the single source; this writes it into every ?v= on the page
# and the footer, so browsers fetch fresh CSS and JS after an update.
cd "$(dirname "$0")" || exit 1
part=${1:-patch}
old=$(cat version.txt)
IFS=. read -r major minor patch <<EOF
$old
EOF
case "$part" in
  major) major=$((major + 1)); minor=0; patch=0 ;;
  minor) minor=$((minor + 1)); patch=0 ;;
  patch) patch=$((patch + 1)) ;;
  *) echo "usage: ./bump.sh [major|minor|patch]"; exit 1 ;;
esac
new="$major.$minor.$patch"
echo "$new" > version.txt
sed -i '' -E "s/\?v=[0-9]+\.[0-9]+\.[0-9]+/?v=$new/g; s#<span id=\"version\">[0-9.]+</span>#<span id=\"version\">$new</span>#" index.html
echo "$old -> $new"
