---
name: match-checks
description: Plan plaid, check and stripe matching at shirt fronts, plackets, pockets, yokes, cuffs and collars using known repeats and seam landmarks.
---

# Match checks and stripes

Start with the closed garment. Ask for the horizontal and vertical repeats, the selected dominant stripe, the direction of the cloth and one finished landmark. Use an actual repeat of the entire motif. Two thick stripes may look similar while their neighboring fine stripes differ.

## Lay out the visible joins

1. Put the fronts in the buttoned position. Mark the button line, overlap edge and exposed placket after folding. Use the same horizontal stripe at a named button on both fronts.
2. Transfer the underlying pattern to the finished perimeter of a patch pocket. Locate the visible pocket face after the top turn and side allowances are folded. Keep its grain parallel to the shirt unless the brief calls for a bias pocket.
3. Carry the main horizontal through the side seam near the armhole or waist. Choose one priority height where the front and back shaping differs. A curved seam can prevent agreement along its full length.
4. Center a strong stripe or check on the back yoke and collar at center back. For paired sleeves and cuffs, compare the same sleeve notch and exposed cuff edge. Check motif direction before flipping a piece.
5. Where a deliberate bias panel interrupts the grid, state its direction and match its center or endpoints. Check the visible side of a rolled cuff separately.

## Calculate a placement shift

Measure motif phase from a common reference along one axis. For positive repeat R, target phase T and current phase C, the shortest signed shift is

```
((T - C + R/2) mod R) - R/2
```

Use a nonnegative remainder. The sign refers to moving the visible motif in the chosen coordinate direction. Moving a paper pattern over stationary cloth reverses that sign. Solve each axis independently.

For a 60 mm repeat with target phase 5 mm and current phase 53 mm, the visible motif moves +12 mm. Another full repeat gives the same alignment. If the cloth is directional, a half turn may change the motif even when stripe centers coincide.

Give the user a piece-by-piece placement table with landmark, grain, repeat, signed shift and priority. Mark any result inferred from an unscaled image as visual only. Finish with the buttoned and rolled views to inspect on the next sample.
