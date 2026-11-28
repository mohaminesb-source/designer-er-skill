# designer-er skill

Generate `.er` files for the revived designER site (`index.html` here).

## Contents

```
designer-er/
  SKILL.md                         skill entry point (frontmatter + workflow)
  README.md                        this file
  references/er-file-format.md     full reverse-engineered file format
  scripts/generate_er.py           spec JSON -> .er generator
  scripts/validate_er.py           .er structure/design checker
  examples/university.json         example input spec
  examples/university.er           example output (browser-verified)
```

## Install in Claude Code

Copy this whole folder to:

```
C:\Users\Pc\.claude\skills\designer-er\
```

Restart Claude Code. The skill is invoked automatically when you ask for an
`.er` file, or explicitly with `/designer-er`.

## Upload to Claude (claude.ai)

Zip the **folder itself** (`designer-er/`) so the archive contains `SKILL.md`
at `designer-er/SKILL.md`, then upload that zip in
**Settings → Skills → Create skill → Upload**. A ready-made zip is at the
workspace root: `designer-er-skill.zip`.

## Quick test

```powershell
cd "C:\Users\Pc\Documents\Code\Designer Polito\skills\designer-er"
python scripts/generate_er.py examples/university.json -o test.er
python scripts/validate_er.py test.er
```

Open `test.er` with `index.html` → **Open project**.
