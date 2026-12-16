# Table sources

## dgbb.csv (single-row deep groove ball bearings, d x D x B in mm)
Read on 16 Dec 2026 from two independent pages; all 64 rows agree except one.
- igus: https://www.igus.co.uk/ball-bearings/wiki/ball-bearing-dimension-table
- Bearingworks: https://www.bearingworks.com/bearing-sizes/
- Partial check, Timken: https://cad.timken.com/viewitems/deep-groove-ball-bearings/deep-groove-ball-bearings--6000--6200--6300--64?plpver=10 (6000, 6001, 6002, 6201, 6202, 6301 agree)

Disagreement: 6208 width. igus 18 mm, Bearingworks 15 mm. We use 18 (fits the 6207=17, 6209=19 trend). Verify against a manufacturer catalogue before the pilot.

## Seals and belts
Oil seals and V-belts are parsed from their size codes (ID x OD x W; section + inside length in inches), so no size table is needed. Conventions from the sources listed in the research notes (Trelleborg rotary seal catalogue, Fenner classical belt listings).
