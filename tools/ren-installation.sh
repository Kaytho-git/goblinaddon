#!/bin/sh
# Starts GoblinAddon as a clean installation (like a new user) in ~/GoblinAddon-test (or $1):
# own state, own work folder and empty logins for gh/claude/codex/gemini there. Your usual logins,
# the work folder and the game's AddOns are not touched (gcpanel/setup.py TEST_DIR).
#   tools/ren-installation.sh            – continue where you were
#   tools/ren-installation.sh --rensa    – start over from scratch (removes the test folder)
cd "$(dirname "$0")/.." || exit 1
DIR="$HOME/GoblinAddon-test"
for a in "$@"; do
    case "$a" in
        --rensa) RENSA=1 ;;
        *) DIR="$a" ;;
    esac
done
if [ -n "$RENSA" ] && [ -d "$DIR" ]; then
    if [ -f "$DIR/.goblinaddon-test" ]; then
        rm -rf "$DIR" && echo "Testmappen borttagen: $DIR"
    else
        echo "$DIR saknar .goblinaddon-test – tas inte bort." >&2
        exit 1
    fi
fi
mkdir -p "$DIR" && touch "$DIR/.goblinaddon-test"
echo "Ren installation i $DIR"
GOBLINADDON_TEST="$DIR" exec ./goblinaddon.py
