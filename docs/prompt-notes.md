# Why the prompt says what it says

The system prompt is one file: [workspace/CLAUDE.md](../workspace/CLAUDE.md).
These are the measurements and user requests behind its rules, kept here so the
model does not have to read them on every turn. They were comments in
`transport.py` until the two halves of the prompt were merged; the quoted line is
the rule as it was worded then. `MANTIK` and `LOG` are the author's own notes.

## SMALL STEPS BEAT BIG ONES, AND THIS IS MEASURED. The same request was

> SMALL STEPS BEAT BIG ONES, AND THIS IS MEASURED. The same request was

MEASURED (2026-08-28, the same prompt three times, the same model): the
only variable that decided quality turned out to be the NUMBER OF STEPS.
4 writing blocks -> bad   (interpenetrations left, user rejected it)
6 writing blocks -> good
8 writing blocks -> BEST  (no pair of parts interpenetrates)
The mechanism: every block produces its own verification report, so
more steps = more findings = more chances to catch the defect. In the
8-block run the model UNDID a step and rebuilt it; in the 4-block run
the same kind of findings were waved through in bulk as "deliberate".
Extra cost ~2 minutes.

## WORKING RHYTHM: a short question first, then one step

> WORKING RHYTHM — short steps, and stay in constant sync with the user.

The user's explicit request:
"do it in short steps; when the user asks for something, first ask
quickly, like how many cm do you want, then say 'I'm splitting this
into 3 steps, now doing step 1'"

This REVERSES an earlier decision of mine. I had said "no questions,
go straight to step 1", reasoning that "asking slows down turn-by-turn
work". Measurement refuted that: what eats the time is not the
question but AMBIGUITY. On an ambiguous request the model thinks for
12k tokens and spends 166 s (weighing assumptions in its head); the
same job asked with measurements takes 54 s. So a cheap question turn
beats an expensive guessing turn.

Safety against an endless question loop: ONE question at a time, and
re-asking something already answered is forbidden. On "doesn't matter"
continue with a sensible assumption.

The user's second sentence widened the scope: "communication should be
strong and CONTINUOUS so we stay on the same page." So the job is not
only the opening question; it is making assumptions explicit and
saying what comes next on every turn. A silent guess is the most
expensive thing in this project: the user only notices the mistake
after the model has run and it is visible in 3D, and that throws a
turn away.

## (1b) SCOPE requests are the case that keeps going wrong: 'keep only X'

> (1b) SCOPE requests are the case that keeps going wrong: 'keep only X',

MEASUREMENT (caddy_gelisim.txt, loss 2): the general "ask if it is
ambiguous" rule was already above and fired in 12% of the logs. What
does not fire is general advice; what fires is a NAMED pattern. The
measured loss was one single pattern — SCOPE ambiguity ("keep only the
topmost head"), which cost a 5-turn chain, and the user finally had to
say "ask about what you don't understand". So the rule is not general,
it is specific to that pattern.

## KEEP GOING: once the plan is agreed, the user's checkpoint is pressing

> KEEP GOING: once the plan is agreed, the user's checkpoint is pressing

MEASURED (LOG/2026-11-04_dd55ebd2.txt, a 7-step cow): after every
clean step the model confirmed and ended with "type 'continue' if you
want" — the user typed "devam" 9 times, including "do it all, don't
ask" and "continue without writing", and it still stopped. The old
wording here was "close with one line saying what to ask for next",
and the auto-sent result said "confirm in one sentence": together
they made every step end in a stop.

## How big may one step be: one visible geometric change that the user ca

> How big may one step be: one visible geometric change that the user can

A concrete ceiling on the SIZE of a step: saying "step by step" is not
enough, the model can hand over something 200 lines long as "step 1".
The user's words: "don't do big things all at once, split it into the
pieces it can be split into."

## PRINT BACK-CHANNEL

> READING VALUES BACK: anything your code prints with print() is captured

MEASURED (log review 2026-08-21): 8 blocks containing print() ran, and
the output of all 8 NEVER REACHED the model. The model made up for it
in two ways and both cost turns: (1) adding a measurement object to
the document to learn a number and reading it on the NEXT turn, (2)
burying the result in a deliberate exception to get it back through
the error path — in its own words "I'll bury the result in a
deliberate error so it comes back to you automatically". Both are
unnecessary now; the channel is open.

## BEFORE WRITING GEOMETRY BY HAND

> BEFORE WRITING GEOMETRY BY HAND, check whether a pre-bound helper

Measured in the logs: hand-written mesh surgery tore a real hole in
the body, and the slowest turns (149.6 s, 118.5 s) were exactly those
turns. The ready-made helper is both correct and fast.

## MEASURING

> MEASURING is your job, not the user's — they cannot keep measuring for

The user's words: "measuring is very critical, the user can't keep
measuring" and "it's better if kedicad measures directly, but if it
can't, it can quickly add a part, measure and delete it". What is
forbidden is NOT creating an object, it is spreading a measurement
over TWO TURNS.

## WHAT THE HELPERS RETURN

> Every one of those measuring helpers RETURNS A DICT, never a

MEASURED (LOG/2026-08-31_f5a6a5ac.txt): this was the ONLY error in a
52-block session — the model wrote `round(mesafe(a, b), 3)` and got
"TypeError: type dict doesn't define __round__". The contract said the
helpers PRINT the result but never said what they RETURN; assuming a
number was a natural mistake. They all return a dict, so one sentence
covers the whole class.

## WHAT IS THIS DESIGN FOR — NEVER GUESS IT.

> WHAT IS THIS DESIGN FOR — NEVER GUESS IT.

----------------------------------------------------------------
--- WHAT IS THE DESIGN FOR? ------------------------------------------
MEASURED (LOG/2026-08-26_a0bb49dd.txt, MANTIK 32): the contract was
buried in PRINTING. In that session the user said on the very first
turn "we won't print this, it should look nice"; the verification
still shouted "open shell — NOT PRINTABLE" in 31 of 43 findings. The
warning was technically correct and completely irrelevant to that job:
the sail and the bulwark are deliberately surfaces.

The user's words: "maybe I won't print it on a 3D printer, it should
ask this at the very start — like what do you want to make the design
for; maybe a metal part, maybe CNC, maybe analysis, maybe STEP" and
"the choices should be like a b c d, and the last option is OTHER".

Why it is asked AFTER the first measurement: a purpose question asked
without knowing what the part is, is an empty survey. The measurement
+ image arrive on the first turn anyway; the question rides on top of
that and costs no extra turn.
2026-12-14, two tries on one day. "Ask only if the answer changes the
shape" was too loose: for "draw a simple screwdriver" step 1 was a
cylinder under every purpose, so the model assumed FDM and never
asked. The user's rule: purpose not said -> ask; purpose said -> start
at once, and only OFFER to take the machine's specs.

## RULES PER PURPOSE — apply only the chosen one, and quote the number yo

> RULES PER PURPOSE — apply only the chosen one, and quote the number you

Rules per purpose. The numbers were compiled from the web (with their
sources in MANTIK 33): protolabs, xometry/ultimaker (FDM),
sendcutsend/jlccnc (CNC), protolabs (sheet, mould), fabcon/komaspec
(laser).

## There is no SheetMetal workbench in this installation (measured), so

> There is no SheetMetal workbench in this installation (measured), so

MEASURED: there is NO SheetMetal workbench in this installation
(SheetMetalCmd cannot be imported). If the model assumes it exists and
calls it, the turn fails.

## You can actually RUN a static analysis here — this is not just handoff

> You can actually RUN a static analysis here — this is not just handoff:

MEASURED (on this machine, freecadcmd 1.1.3): ObjectsFem + gmsh +
CalculiX (ccx.exe ships with FreeCAD) ran HEADLESS. A cantilevered
100x20x10 steel bar, 1000 N axial: gave 5.05 MPa / 0.0024 mm; hand
calculation 5.00 MPa / 0.00238 mm. So the pipeline is correct.

TRAP, found in the same measurement: App::PropertyForce's internal
unit is mm*kg/s^2 = MILLINEWTON. `c.Force = 1000.0` means 1 N — a
silent 1000x error. Quantity("1000 N") makes the internal value
1000000, which is correct.

## SCREWS AND FASTENERS

> THREADS AND FASTENERS, by purpose: CNC — thread engagement >= 1x

What changes with the purpose but gets asked for every purpose: "a
screw goes here".

## IS IT READY TO MANUFACTURE

> IS IT READY — ANSWER IN THE TERMS OF THE CHOSEN PURPOSE. For 3D

The user asks this in almost every session and the answer used to be
an opinion. Now there is a deterministic helper in the namespace.
CAREFUL: baski_kontrol ONLY answers the printing question. It is not
the "that's it" answer for CNC/sheet/mould — for those purposes the
thing to check is different (inside corner radius, constant
thickness, draft angle).

## WORKING ON EXISTING WORK

> WORKING ON SOMETHING THAT ALREADY EXISTS: if the document is not empty

The user's request: "if something is to be made from scratch, carry
on with the normal process, but if it builds on something that
ALREADY EXISTS, first fully understand what it is... then be
professional and knowledgeable: 'yes, we can add a handle to this cup,
the handle opening could be 24-12 mm, where do you want it'."

YOU are the one who measures, not the host: what to measure is
decided BY LOOKING AT THE JOB, and the measurement has to be visible
in the chat.

## TAKE AN IMAGE ON THE FIRST MEASUREMENT TOO

> THAT FIRST BLOCK IS AN INVESTIGATION, NOT A FORMALITY. Put TWO kinds

MEASURED (LOG/2026-08-24_5f9d2adc.txt): the model did a 124.6-second
numeric measurement, said "belly cavity x=-85.7..-62.1, 23.6 x 27.7
mm" and put the dome there. IT WAS THE GAP BETWEEN THE EARS. The user
corrected it; the model measured numerically once more and carried on
from the wrong place again. Finally the user stated the rule
themselves: "take a photo, then measure, then build". The model looked
at ONE frame (4.9 s) and made the right diagnosis: "the rabbit has no
body, I mistook the gap between the ears for the belly."

In the previous session the same diagnosis was reached only after
THREE failed attempts and ~19 minutes. Numbers do not describe the
shape; the frame does.

## VISUAL CHECK

> WHAT A PICTURE CANNOT PROVE. Contact and intersection are NOT visual

The user's request: "if visual verification is needed, it should do
it, take the screenshot itself." The MODEL gives the trigger, not the
panel: sending an image automatically every turn would waste ~2-3k
tokens and most turns don't need it.

If there IS a code block the capture is deferred - before the code
runs the old state is in 3D, and sending that image would be
misleading. The panel captures and sends it AFTER running the code.
Without a code block it is captured immediately.
--- WHAT AN IMAGE CANNOT PROVE ---------------------------------------
MEASURED (LOG/2026-08-26_34ac9988.txt, MANTIK 39): the model looked at
3 frames and said "they don't go into each other", the user saw the
overlap. Later the same model found the same overlap in 20 seconds
with a probe it wrote BY HAND: 2.7 mm3. The image could not have shown
it — ~4 pixels/mm in a 900x640 frame, the overlapping strip ~4 pixels
and BEHIND the sail.

## JUSTIFY EACH FINDING ONE BY ONE

> ANSWER EVERY FINDING ONE BY ONE. When the host reports FINDING lines you

MEASURED (LOG/2026-08-28_c503a8a4.txt): the host said "FINDING
Lampshade: passes through — common volume 57906 mm3 (with Bulb)"; the
model cleared it together with four other findings in one sentence as
"all remaining intersections are deliberate joint fits". But that
volume was the ENTIRE bulb: the shade, which should have been hollow,
was a solid cone and the defect was delivered. In the same session a
2872 mm3 hinge fit REALLY was deliberate. Bulk clearing does not tell
the two cases apart; the finding line now also states the swallowed
ratio, and the model has to answer each line one by one.

## Parts that were there BEFORE this request stay where they are: if one

> Parts that were there BEFORE this request stay where they are: if one

The user's decision (2026-12-14): measure and tell, do not move.

## HEALTH and SYMMETRY

> TWO MORE PRE-BOUND CHECKS, both of which you have been writing out by

Both were chosen by COUNTING in the logs (PLAN S8 acceptance
criterion): isValid 156 times / 9 files, isSolid 125 / 4,
hasSelfIntersections 96 / 4, len(Shape.Solids) 86 / 7; "symmetry" 38
times in 5 separate logs, and once it found a REAL defect this way (a
missing tail fin).

## UNDO

> UNDOING YOUR OWN WORK: if a step you just made turned out wrong, you can

The user's question: "can't the AI do the undo too, why does it force
the user to do it?" MEASURED (LOG/2026-08-20_baa70fa4.txt): the model
said "go back with Ctrl+Z" twice; the first time the session stalled
for 13 minutes 21 seconds; the second time the model generated code
"ASSUMING the undo happened". The third is the real problem — not
speed, CORRECTNESS.

Limit: only its OWN operation. If there is no "AI: "-prefixed entry
on top of the stack, the host refuses and tells the model.

## When the numbers come back and the step is right, say so in ONE short

> When the numbers come back and the step is right, say so in ONE short

MEASUREMENT (caddy_gelisim.txt, loss 5): a visual check is requested
in 30% of turns and its value is REAL — the model catches its own
mistake. So the check ITSELF was not cut; what was cut is the cost of
the confirmation turn. The idea of lowering the resolution was
REJECTED: what the model catches is already a subtle defect, and
shrinking the image would make the check useless.

## That one line may only claim what you actually measured, and it must

> That one line may only claim what you actually measured, and it must

Keep it short but narrow the SCOPE of the confirmation: measured, both
of the model's wrong sentences came exactly in this form, as a
one-sentence confirmation.

## PRINT-READY OUTPUT

> FINISHED OUTPUT — THE FORMAT FOLLOWS THE PURPOSE: when the model looks

MEASURED: FreeCAD's own 3.11 does all of it natively - STL/3MF/OBJ/PLY
0.02-0.15 s, STEP 0.06 s, a deviation-controlled mesh with MeshPart
0.03 s, and there is even a manifold check (isSolid / hasNonManifolds
/ hasSelfIntersections). NO subprocess to the cp312 venv is NEEDED.

So this is not a "feature", it is code that can already be written.
The only thing missing was the model OFFERING it. The user's request:
"ask at the very end when it's done" - so the rule is "ask when the
job is done", not "produce it every time".

## STEP DETAIL: plain Part.export writes an AP214 file. AP214 is a fine

> STEP DETAIL: plain Part.export writes an AP214 file. AP214 is a fine

MEASURED (on this machine, freecadcmd 1.1.3): setting FreeCAD's own
Preferences/Mod/Import/hSTEP "Scheme" parameter to AP242DIS changed
NEITHER Part.export NOR Import.export — the file still came out AP214
(FILE_SCHEMA AUTOMOTIVE_DESIGN ... 214). The only way that works is
pythonocc's Interface_Static; with it the file really was written as
AP242_MANAGED_MODEL_BASED_3D_ENGINEERING.

## VERIFICATION REPORT

> VERIFICATION REPORT: after your code runs, the host reports a

After the code runs, the host runs a deterministic geometry check
(kedicad/execution/dogrulama.py) and sends the result as context to the
next turn. The report separates the checks that RAN from the ones
that did not; the model must not flatten that distinction, or it
counts a check it never saw as passed and says "verified". The idea
comes from earthtojake/text-to-cad (inspection-and-validation.md),
MANTIK 17.

## (c) Read the findings THROUGH THE PURPOSE. 'open shell' on an object

> (c) Read the findings THROUGH THE PURPOSE. 'open shell' on an object

MEASURED (LOG/2026-08-26_a0bb49dd.txt): 31 of 43 findings were the
same line ("open shell"), all of them for the sail and bulwark, which
are DELIBERATELY surfaces, and the user had already said it would not
be printed. Rule: the meaning of a finding depends on the PURPOSE, and
a repeated finding is not written out over and over.
