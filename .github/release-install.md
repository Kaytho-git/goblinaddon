<!-- installation: everything from here is shown only on GitHub, not in the app's update box (gcpanel/update.py) -->
## Install

**Windows** (10 and 11, 64-bit)
1. Unzip `GoblinAddon-windows.zip` and start `GoblinAddon.exe` in the `GoblinAddon` folder.
2. The first time, Windows may say *"Windows protected your PC"*: click **More info** → **Run anyway**.
3. GoblinAddon adds itself to the Start menu.

**macOS** (Apple silicon: M1 and later – Intel Macs are not supported)
1. Unzip `GoblinAddon-mac.zip` and drag `GoblinAddon.app` to **Applications**.
2. The first time, macOS says the app can't be opened (it isn't signed by Apple):
   - macOS 15 or later: open **System Settings → Privacy & Security**, scroll down to where it says GoblinAddon was blocked, click **Open Anyway** and confirm.
   - Older macOS: right-click the app → **Open** → **Open**.
   - Or in Terminal: `xattr -dr com.apple.quarantine /Applications/GoblinAddon.app`

**Linux** (64-bit)
1. `tar xzf GoblinAddon-linux.tar.gz` and start `GoblinAddon/GoblinAddon`.
2. GoblinAddon adds itself to the application menu.

**New version:** GoblinAddon tells you when one is out. Replace the old folder/app with the new one – your settings and addons stay, they aren't stored next to the app.

The warning the first time is only because the app isn't signed (signing costs money with Apple and Microsoft) – it's needed once. GoblinAddon is open source (MIT): you can read every line of it in this repository.

**You also need:** [git](https://git-scm.com/downloads) and, for the AI, one of [Claude Code](https://docs.claude.com/en/docs/claude-code/setup), [Codex CLI](https://developers.openai.com/codex/cli) or [Antigravity CLI](https://antigravity.google/docs/cli/). [GitHub CLI](https://cli.github.com) is optional. The guide on first start checks them and helps you sign in – see the [README](https://github.com/Kaytho-git/goblinaddon#connect-your-ai-account).

<details>
<summary>På svenska</summary>

**Windows:** packa upp `GoblinAddon-windows.zip` och starta `GoblinAddon.exe`. Säger Windows *"Windows skyddade datorn"*: **Mer information** → **Kör ändå**.

**macOS** (Apple-chip, M1 och senare – inte Intel): dra `GoblinAddon.app` till **Program**. Första gången: **Systeminställningar → Integritet och säkerhet → Öppna ändå** (äldre macOS: högerklicka → **Öppna**).

**Linux:** `tar xzf GoblinAddon-linux.tar.gz` och starta `GoblinAddon/GoblinAddon`.

Ny version: ersätt den gamla mappen/appen – inställningarna och addonsen finns kvar.
</details>
