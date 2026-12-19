<!-- installation: allt härifrån visas bara på GitHub, inte i programmets uppdateringsruta (gcpanel/update.py) -->
## Installera

**Windows**
1. Packa upp `GoblinAddon-windows.zip` och starta `GoblinAddon.exe` i mappen `GoblinAddon`.
2. Första gången kan Windows säga *"Windows skyddade datorn"*: klicka **Mer information** → **Kör ändå**.
3. GoblinAddon lägger sig själv i Start-menyn.

**Mac** (Apple-chip, M1 och senare)
1. Packa upp `GoblinAddon-mac.zip` och dra `GoblinAddon.app` till **Program**.
2. Första gången säger Mac att appen inte kan öppnas (den är inte signerad hos Apple):
   - macOS 15 eller senare: öppna **Systeminställningar → Integritet och säkerhet**, längst ner står att GoblinAddon blockerades – klicka **Öppna ändå** och bekräfta.
   - Äldre macOS: högerklicka på appen → **Öppna** → **Öppna**.
   - Eller i Terminalen: `xattr -dr com.apple.quarantine /Applications/GoblinAddon.app`

**Linux**
1. `tar xzf GoblinAddon-linux.tar.gz` och starta `GoblinAddon/GoblinAddon`.
2. GoblinAddon lägger sig själv i programmenyn.

**Ny version:** ersätt den gamla mappen/appen med den nya. Dina inställningar och addons finns kvar – de sparas inte bredvid programmet.

Varningen första gången beror bara på att programmet inte är signerat (det kostar pengar hos Apple och Microsoft) – det behövs bara en gång.
