#!/bin/zsh

cd -- "${0:A:h}" || exit 1
export PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"

launch_status=1
if ! command -v uv >/dev/null 2>&1; then
    print -r -- 'Install uv, then run make setup from the project folder.'
elif [[ ! -d .venv ]]; then
    print -r -- 'The Python environment is missing. From the project folder, run make setup.'
else
    trap ':' INT
    UV_OFFLINE=1 uv run --no-sync python scripts/start.py --prepare-mac-network "$@"
    launch_status=$?
    trap - INT
fi

printf '\nPress Enter to close this window.'
read -r
exit "$launch_status"
