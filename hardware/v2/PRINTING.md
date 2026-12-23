# Kartenscanner v2 – printing and assembly

[Deutsch](DRUCKEN.md)

The idea of sliding cards over a ramp into a slot comes from the ScryScanner on MakerWorld. This holder was designed from scratch and contains none of its files.

All parts print **without supports**. To regenerate them after changing a measurement: `.venv\Scripts\python hardware\scanner_v2.py`

| Part | File | Position on the bed | Estimate |
|---|---|---|---|
| Base | `unterteil.stl` | as it is, floor down | about 150 g |
| Pillar (2×) | `saeule.stl` | **lying down** on one side of the octagon | about 12 g each |
| Phone plate | `platte.stl` | plate floor down, rim and block point up | about 45 g |
| Insert for cards without sleeves | `einsatz_ohne_huelle.stl` | as it is | about 20 g |

`kartenscanner_v2.3mf` contains the base, both pillars and the plate, arranged for a 256 mm bed (a tight fit, 252 mm wide). Print the insert separately, it does not fit on the same bed.

According to Bambu Studio (P2S, 0.2 mm, 3 walls, 15 % grid, no supports) the base, the plate and both pillars together take 223 g and 6.5 hours. The values per part are estimated from that.

## Slicer settings

- Layer height 0.2 mm, supports **off**
- Base and plate: 3 walls, 10–15 % infill (gyroid or grid)
- Pillars: 4 walls, 25 % infill. Printed lying down, the layers run lengthwise, so the pillars no longer snap across.
- The plate is 178 mm long and also fits 180 mm beds (A1 mini) when printed alone.

## Assembly

1. **Magnets (10 × 2 mm)**, 8 pieces: one at the bottom of each of the two sockets in the base, one in both ends of each pillar, one in each of the two holes in the plate and one at the back of each of the two pillar compartments. Fix them with a drop of super glue.
   **Check the polarity first:** pillar end and counterpart must attract each other. The easiest way is to glue the magnets into the base and the plate first, place the pillar magnet on the glued one (it turns the right way round by itself), mark its top with a pen and glue it in that way.
2. Put the pillars into the base and place the plate on top. The pillars have 0.25 mm of play per side and slide in and out easily. The magnets hold everything together.
3. Insert the iPhone with the screen facing up and the camera towards the pillars.
4. On the phone page, tap **Settings › Find frame** once with a card in the slot.

## Storing the pillars

There is a compartment for one pillar at the bottom left and bottom right of the base. Slide the pillar in from the front until the magnet at the back holds it. To take it out, pull the end of the pillar forward with your finger in the recess. If the pillar is pushed away instead of held, insert it the other way round. It is best to glue the magnet in the compartment so that it attracts the lower end of the pillar. For transport, simply place the plate on top of the slot.

The side rails make the base 109 mm wide. This also keeps the 17 cm tower steady.

## Which color?

- **Base:** matte and in a color that stands out from your card borders and sleeves. Matte **gray** is the safest choice. Black is a poor choice if you scan black sleeves or Magic cards with a black border, because "Find frame" cannot tell the card edge from the floor. Avoid silk or glossy PLA, it reflects the light into the camera.
- **Pillars and plate:** any color, black works well. Use regular PLA for the pillars, not silk (silk is more brittle).

## Cards with and without sleeves

- The slot measures 71 × 97 mm inside. Cards in single and double sleeves fit.
- For cards **without sleeves**, put the insert into the slot so they always lie in the same place. Then tap "Find frame" once.
- The edge of the ramp is 50 mm above the floor. That is how high the stack can get, about 70 sleeved cards. Then lift the stack out at the finger recesses.

## Assumptions I could not check

- Phone dimensions, lens position and 0.6 mm of play come from the first plate, which fit well.
- Sleeves up to 68 × 94 mm. If yours are larger, increase `BIN_W`/`BIN_L` in the script.
- 0.25 mm of play is a good value for most printers. If it is too loose or too tight on yours, change `FIT` in the script.
