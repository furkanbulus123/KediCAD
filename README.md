# KediCAD

**Talk to FreeCAD. An AI assistant that builds with you, then measures what it built.**

> **Windows 10 / 11 only for now.** Linux and macOS are [on the list](https://github.com/furkanbulus123/KediCAD/issues/1).

https://github.com/user-attachments/assets/2cfa3f8e-b67b-40ed-ae7c-c576d6d24644

You draw something, ask for the next step, and keep drawing. It all happens in
the same open document.

| ![Toy pickup truck](docs/truck.png) | ![Sailing ship](docs/ship.png) | ![Alien figurine](docs/alien.png) |
|---|---|---|
| Toy pickup truck | Sailing ship | Printable figurine in 3 parts |

## Why I made it

AI is happy to look at a screenshot and say "looks good" while two parts run
through each other. KediCAD checks with numbers instead:

- **It measures every step.** Overlaps, broken solids, real sizes.
- **You stay in charge.** Code runs only when you press **Run**, and one `Ctrl+Z` undoes the whole step.
- **You can keep editing.** You get normal FreeCAD objects, not a frozen shape.

## Install

1. In FreeCAD 1.1, open **Tools → Addon manager**, search for **KediCAD** and install it.
2. Install [Claude Code](https://docs.anthropic.com/en/docs/claude-code) and run `claude` once to sign in. You need a Claude Pro or Max plan.
3. Restart FreeCAD and pick **KediCAD** from the workbench list.

Then just ask:

> *"Add four M3 mounting holes, 5 mm from each corner."*

To point at something, select a face or edge and press **@ Selection**.

Want the cat in every workbench? Turn on **KediCAD → Show KediCAD button in every workbench**.

![The cat icon in the FreeCAD toolbar](docs/where_to_find.png)

## Good to know

- **Privacy:** your messages, a description of the open document, results of the code you run and some screenshots of the 3D view go to Anthropic. KediCAD asks you first, and collects nothing itself. [Full list](PRIVACY.md)
- **Cost:** KediCAD is free. The AI uses your Claude plan. If `ANTHROPIC_API_KEY` is set, that key is billed instead.
- **Backups:** your document is copied before the first AI change. Find the copies in **KediCAD → Backups...**
- **"claude command not found"?** Do step 2 again, then restart FreeCAD.

## Testers and contributors wanted

**Testing helps the most, and you don't need to write code.** Try KediCAD on a
real part and [tell me](https://github.com/furkanbulus123/KediCAD/issues) what
went well and what broke. The chat log helps a lot
(**History** button). It contains your file names, so look through it before sharing.

**Pull requests are welcome too**, big or small. Linux and macOS support is the
most wanted one. Start with [CONTRIBUTING](CONTRIBUTING.md) and
[ARCHITECTURE](ARCHITECTURE.md).

[MIT](LICENSE) license.
