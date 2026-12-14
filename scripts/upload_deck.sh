#!/bin/bash
# Uploads the deck on main, plus the people photo that is not in git, then checks the public copy.
# Only the laptop that holds presentation/media/ and the Vercel sign-in can run this.
set -euo pipefail
cd "$(dirname "$0")/.."
photo=presentation/media/photos/people.jpg
link=presentation/out/zen-glasses-deck/.vercel/project.json
for file in "$photo" "$link"; do
    [ -f "$file" ] || { echo "Stopped, nothing was uploaded: $file is missing on this laptop."; exit 1; }
done

folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT
git fetch --quiet origin main
git archive origin/main vercel.json presentation | tar -x -C "$folder"
# Only this one picture: the rung 7 pictures in media/ must never be public.
mkdir -p "$folder/presentation/media/photos" "$folder/.vercel"
cp "$photo" "$folder/presentation/media/photos/"
cp "$link" "$folder/.vercel/"
team=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["orgId"])' "$link")
npx --yes vercel@latest deploy --prod --yes --cwd "$folder" --scope "$team"

site=https://zen-glasses-deck.vercel.app
for _ in 1 2 3 4 5 6 7 8 9 10; do
    if curl -fsS "$site/media/photos/people.jpg" 2>/dev/null | cmp -s - "$photo"; then
        echo "Done: $site is updated and the people photo is there."
        exit 0
    fi
    sleep 3
done
echo "Uploaded, but the people photo does not load at $site. Run this again."
exit 1
