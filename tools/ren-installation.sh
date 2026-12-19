#!/bin/sh
# Startar GoblinAddon som en ren installation (som en ny användare) i ~/GoblinAddon-test (eller $1):
# egen state, egen arbetsmapp och tomma inloggningar för gh/claude/codex/gemini där. Dina vanliga inloggningar,
# arbetsmappen och spelets AddOns rörs inte (gcpanel/setup.py TEST_DIR).
#   tools/ren-installation.sh            – fortsätt där du var
#   tools/ren-installation.sh --rensa    – börja om från början (tar bort testmappen)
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
