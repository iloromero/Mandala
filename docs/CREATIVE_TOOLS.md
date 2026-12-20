[Home](../README.md) › [Docs Hub](README.md) › **Design & Explore**

# Creative Tools

**On this page:** [Locks](#locks) · [Surprise Me](#surprise-me) · [Vary](#vary) · [Evolve](#evolve) · [Chance and repeatability](#chance-and-repeatability)

Three tools find new designs from the one on the canvas. All of them respect your locks, and every result can be undone.

| Tool | Where | Good for |
|---|---|---|
| [Surprise Me](#surprise-me) | Top bar | A completely new start |
| [Vary](#vary) | Right panel | Many versions of a design you like |
| [Evolve](#evolve) | Right panel | Mixing the best of several designs |

![The Vary, Evolve, Parts, and Files tabs](images/side-panel.png)

## Locks

Close the lock of a setting to keep it in all results. Size, laser limits, and the material are locked from the start. Lock **Primary construction** to keep the pattern and change only its details.

## Surprise Me

Every press gives another design that can be cut.

- It changes symmetry, depth, motifs, rings, curves, and chance. Frame, bridges, size, and laser limits stay.
- It makes up to eight attempts and skips designs that cannot be cut or are too heavy to calculate. If none works, a message says why.
- Press **Undo** to go back.

## Vary

1. Choose **How many**: 8 to 24.
2. Choose the **Strength**. It is the chance that each setting changes, and how far it may move.
3. Press **Generate**.

| Strength | Result |
|---|---|
| 10 to 20% | Close to your design |
| 30 to 50% | Clearly different versions |
| 60% and more | New patterns |

Vary changes symmetry, depth, motifs, rings, curves, and the frame. Size, bridges, and laser limits stay. Versions that look the same are left out, so you may get fewer than you asked for; raise the strength or open some locks to get more.

Under each picture, **Use** puts the version on the canvas, and **+ Parent** picks it for Evolve. *cannot be cut yet* marks a version that needs **AI Fix Alerts**.

## Evolve

1. Pick 2 to 4 parents. Press **+ Parent** under a picture, or load any preset or project and press **Add the design on the canvas**.
2. Press **Mix parents**. You get up to 12 children.
3. Pick the best children as new parents and mix again.

- A child takes whole groups of settings, such as *Motif Geometry* or *Borders & Framing*, from one parent each. Then a few settings change by chance.
- **The first parent** decides the outer shape, the laser limits, and the locks. The size can come from another parent of the same shape only if its lock is open.
- Children that can be cut come first. Among them, different patterns and a balanced share of openings are preferred.
- An uploaded motif can be a parent. A child that takes its pattern also takes the copied sector.

Closing the right panel keeps your versions and parents. Reloading the page does not.

## Chance and repeatability

Everything random follows from a seed, so the same design with the same seed is always drawn in the same way. **Surprise Me**, **Vary**, and **Evolve** choose a new seed at every press. Over the [API](API_GUIDE.md#creative-tools) you can give the seed yourself and get the same set again.

The dice in the top bar changes the seed of the design. This matters for **Scale jitter**, **Rotation jitter**, **Second pattern medallions**, and for patterns that use **Overall variation intensity**.

---

← [Parameter Dictionary](PARAMETER_DICTIONARY.md) · [Docs Hub](README.md) · [Recreating a Design](UPLOAD_DESIGN.md) →
