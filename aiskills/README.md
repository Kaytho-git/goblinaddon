# aiskills

GoblinAddon's skills for the AI in the chat (SKILL.md, the format Claude Code, Codex and Antigravity share).
Before a run, gcpanel/aiskills.py puts these and the user's own (state/skills/<name>/SKILL.md; the same name
replaces one of these) into state/skills-active/, a plugin Claude loads for that run only (`--plugin-dir`);
Codex and Antigravity get the folder, names and descriptions in the system text. Nothing is installed in the
user's own folders or repos. Keep the descriptions short: they are sent with every message.
