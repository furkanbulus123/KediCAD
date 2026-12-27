# KediCAD

**Talk to FreeCAD. An AI assistant that builds with you, then measures what it built.**

> **Works on Windows 10 / 11 and Linux.** Tested on Fedora 45 with the FreeCAD 1.1.4 AppImage. macOS is [on the list](https://github.com/furkanbulus123/KediCAD/issues/1).

![Demo: from a sketch to a finished FreeCAD part with Full-auto](docs/demo.webp)

*One sketch, one sentence, two minutes.*

You draw something, ask for the next step, and keep drawing. It all happens in
the same open document.

| ![Planetary gear set](docs/gears.png) | ![Cut-away bearing block](docs/bearing.png) | ![Piston and crank mechanism](docs/engine.png) |
|---|---|---|
| Planetary gear set | Bearing block, cut open | Piston and crank mechanism |

*Each one came from a single message with Full-auto, in 6 to 8 minutes. KediCAD measured the parts: none of them overlap.*

## Why I made it

AI is happy to look at a screenshot and say "looks good" while two parts run
through each other. KediCAD checks with numbers instead:

- **It measures every step.** Overlaps, broken solids, real sizes.
- **You stay in charge.** Code runs only when you press **Run** (or turn on **Full-auto**), and one `Ctrl+Z` undoes the whole step.
- **You can keep editing.** You get normal FreeCAD objects, not a frozen shape.

## Install

1. In FreeCAD 1.1, open **Tools → Addon manager**, search for **KediCAD** and install it.
2. Install and sign in to one of:
   - [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (Opus, Sonnet)
   - [Codex CLI](https://developers.openai.com/codex/cli/) (Sol, Astra; KediCAD opens the sign-in page with your first message)
   - Hermes Agent CLI (`hermes`; choose your configured default, aliases, provider models, or a custom model right in the panel)
   - Antigravity CLI (`agy`; Neon, Carbon, Hydrogen)
3. Restart FreeCAD and pick **KediCAD** from the workbench list.

![The cat icon in the FreeCAD toolbar](docs/where_to_find.png)

## Use

Pick a model and effort level in the panel, then ask for a change.

> *"Add four M3 mounting holes, 5 mm from each corner."*

- **Point at something:** select a face or edge and press **@ Selection**.
- **Show it a photo, sketch or spec:** press the paperclip, paste with `Ctrl+V`, or drop the file on the panel (images, `.txt`, `.md`, `.csv`).
- **Let it run on its own:** turn on **Full-auto** and the AI works until the job is done. Nobody reads the code before it runs then, so don't use it on files you don't trust.
- **Get the cat in every workbench:** turn on **KediCAD → Show KediCAD button in every workbench**.

## Good to know

- KediCAD is free. Your AI provider may charge for usage.
- It asks before sharing data with each provider. [See what gets sent](PRIVACY.md).
- Your document is copied before the first AI change. Find the copies in **KediCAD → Backups...**

## Help out

**Testing helps the most, and you don't need to write code.** Try KediCAD on a
real part and [tell me](https://github.com/furkanbulus123/KediCAD/issues) what
broke. The chat log helps a lot (**History** button), but it contains your file
names, so look through it before sharing.

Pull requests are welcome too, macOS support most of all. Start with
[CONTRIBUTING](CONTRIBUTING.md).

[MIT](LICENSE) license.
