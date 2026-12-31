# KediCAD

**Talk to FreeCAD. An AI assistant that builds with you, then measures what it built.**

> **Works with FreeCAD 1.1 and 26.3, on Windows 10 / 11 and Linux.** Tested on Windows with both, and on Fedora 45 with the 1.1.4 AppImage. macOS is [on the list](https://github.com/furkanbulus123/KediCAD/issues/1).

![Demo: from a sketch to a finished FreeCAD part with Full-auto](docs/demo.webp)

*One sketch, one sentence, two minutes.*

You draw something, ask for the next step, and keep drawing. It all happens in
the same open document.

| ![Planetary gear set](docs/gears.png) | ![Cut-away bearing block](docs/bearing.png) | ![Piston and crank mechanism](docs/engine.png) |
|---|---|---|
| **Planetary gear set** | **Bearing block, cut open** | **Piston and crank mechanism** |
| *"Design a planetary gear set, module 1.5, 20 degree pressure angle, 12 mm thick: 18-tooth sun gear, three 18-tooth planets, 54-tooth internal ring gear with six M4 mounting holes in its rim, a three-arm carrier plate behind the planets with a pin through each planet, and an 8 mm input shaft through the sun. Use real involute teeth that mesh with a little backlash. The front must stay open so all the teeth are visible. Give the sun, planets, ring, carrier and shaft different realistic metal colours. It is for a catalogue picture, so make it look finished: chamfers, hubs, small details. Distance checks between gears are slow: check each meshing pair only once, at the end, with the volume of common()."* | *"Design a pillow block for a 6204 ball bearing (20 x 47 x 14 mm): a cast-style housing with a foot, two M10 bolt slots, ribs and a grease nipple, the bearing with inner ring, outer ring, cage and 8 balls, a 20 mm shaft with a keyway, and hex bolts with washers in the foot. Cut away the front quarter of the housing and of the outer ring so the balls are visible. Check that no parts overlap. Give the housing, rings, balls, cage, shaft and bolts different realistic colours. It is for a catalogue picture, so make it look finished: fillets, chamfers, small details."* | *"Design a single-cylinder engine crank mechanism: a 50 mm bore piston with three ring grooves, rings and a wrist pin, an I-beam connecting rod with a bolted big-end cap, a crankshaft with 44 mm stroke, two counterweights and main journals, and a finned cylinder that is cut in half so the piston is visible. Put the crank at 40 degrees after top dead centre and place every part exactly where the slider-crank geometry says. Check that no parts overlap. Give the parts different realistic metal colours. It is for a catalogue picture, so make it look finished: fillets, chamfers, bolts, small details."* |

*Each one came from the single message under it, with Full-auto, in 6 to 8 minutes. KediCAD measured the parts: none of them overlap. All models made in Opus 5.5 medium.*

## Why I made it

AI is happy to look at a screenshot and say "looks good" while two parts run
through each other. KediCAD checks with numbers instead:

- **It measures every step.** Overlaps (STL files too), broken solids, real sizes. Slow overlap checks run in the background.
- **You stay in charge.** Code runs only when you press **Run** (or turn on **Full-auto**), and one `Ctrl+Z` undoes the whole step.
- **You can keep editing.** You get normal FreeCAD objects, not a frozen shape.

## Install

1. In FreeCAD 1.1 or newer, open **Tools → Addon manager**, search for **KediCAD** and install it.
2. Install [Claude Code](https://docs.anthropic.com/en/docs/claude-code) and sign in (Opus, Sonnet), or install [Codex CLI](https://developers.openai.com/codex/cli/) (Sol, Astra; KediCAD opens the sign-in page with your first message).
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
