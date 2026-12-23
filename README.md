# KediCAD

**Talk to FreeCAD. An AI assistant that builds with you, then measures what it built.**

> **Windows 10 / 11 only for now.** Linux and macOS are [on the list](https://github.com/furkanbulus123/KediCAD/issues/1).

[![Demo video: from a sketch to a finished FreeCAD part](docs/demo.png)](https://github.com/furkanbulus123/KediCAD/releases/download/v0.8.1/kedicad_demo.mp4)

*One sketch, one sentence, two minutes. Click the picture for the video.*

You draw something, ask for the next step, and keep drawing. It all happens in
the same open document.

| ![Toy pickup truck](docs/truck.png) | ![Sailing ship](docs/ship.png) | ![Alien figurine](docs/alien.png) |
|---|---|---|
| Toy pickup truck | Sailing ship | Printable figurine in 3 parts |

## Why I made it

AI is happy to look at a screenshot and say "looks good" while two parts run
through each other. KediCAD checks with numbers instead:

- **It measures every step.** Overlaps, broken solids, real sizes.
- **You stay in charge.** Code runs only when you press **Run** (or turn on **Full-auto**), and one `Ctrl+Z` undoes the whole step.
- **You can keep editing.** You get normal FreeCAD objects, not a frozen shape.

## Install

1. In FreeCAD 1.1, open **Tools → Addon manager**, search for **KediCAD** and install it.
2. Install and sign in to [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (Opus or Sonnet) or install [Codex CLI](https://developers.openai.com/codex/cli/) (Sol or Astra; KediCAD opens the sign-in page with your first message).
3. Restart FreeCAD and pick **KediCAD** from the workbench list.

Pick a model and effort level in the panel, then ask for a change.

> *"Add four M3 mounting holes, 5 mm from each corner."*

To point at something, select a face or edge and press **@ Selection**.

To show it a photo, sketch or spec, press the paperclip, paste with `Ctrl+V`, or
drop the file on the panel (images, `.txt`, `.md`, `.csv`).

Don't want to press **Run** at every step? Turn on **Full-auto** next to the
paperclip and the AI works until the job is done. Nobody reads the code before it
runs then, so don't use it on files you don't trust.

Want the cat in every workbench? Turn on **KediCAD → Show KediCAD button in every workbench**.

![The cat icon in the FreeCAD toolbar](docs/where_to_find.png)

## Good to know

- KediCAD asks before sharing data with each provider. [See what gets sent](PRIVACY.md).
- KediCAD is free. Your AI provider may charge for usage.
- **Backups:** your document is copied before the first AI change. Find the copies in **KediCAD → Backups...**

## Testers and contributors wanted

**Testing helps the most, and you don't need to write code.** Try KediCAD on a
real part and [tell me](https://github.com/furkanbulus123/KediCAD/issues) what
went well and what broke. The chat log helps a lot
(**History** button). It contains your file names, so look through it before sharing.

**Pull requests are welcome too**, big or small. Linux and macOS support is the
most wanted one. Start with [CONTRIBUTING](CONTRIBUTING.md) and
[ARCHITECTURE](ARCHITECTURE.md).

[MIT](LICENSE) license.
