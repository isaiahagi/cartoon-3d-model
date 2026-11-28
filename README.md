# cartoon-3d-model: a Claude skill

Ask Claude for a cartoon 3D model and it writes a Blender script, renders previews, fixes what looks wrong and exports game-ready files.

![Sample mushroom](sample-preview.png)

## You need

- Claude Code, or another Claude app that can run commands on your computer
- Blender 4.x (tested with 4.4.3 on Windows)

## Install

Download [cartoon-3d-model.skill](cartoon-3d-model.skill) (it is a zip file) and unzip it, or copy the `cartoon-3d-model` folder from this repository, so that you have:

- Windows: `%USERPROFILE%\.claude\skills\cartoon-3d-model\SKILL.md`
- macOS and Linux: `~/.claude/skills/cartoon-3d-model/SKILL.md`

Start a new Claude session afterwards.

## Use

> Make me a cartoon treasure chest, about 40 cm wide, for Unity.

Attach a reference picture for the closest match.

## License

[MIT](LICENSE)
