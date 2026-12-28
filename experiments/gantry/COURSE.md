# Gantry course

Follow the decks east (+X). Hold run for the long gaps. Steer right (+Z)
across the freight yard, left down the dogleg, then right across the
shuttle. Climb the switchback and turn right into the substation. Walk
back to recover a missed power cell. The door opens with all five.

| Deck | Feature |
| --- | --- |
| 1 | Descending freight lift, 6 s round trip |
| 2, 5, 8, 11, 14 | Power cells in route order |
| 3, 12 | Hot vents on the left and right respectively |
| 4 | Lateral cross rail, 4 s round trip |
| 9 | Longitudinal shuttle, 200 ticks round trip |
| 15 | Exit |

Each input advances one tick at 60 Hz. The actor walks at 4.5 m/s and
runs at 7.5 m/s. Its feet start at the origin. Dropping below −6 m or
touching either vent ends the run.

The demo counts completed ticks from zero. Boundary 32 still has support.
Input 32 walks off. Inputs 33–35 use up three grace ticks. Input 36
presses jump. The original buffers the press and falls at boundary 91.
With four grace ticks the same press launches. The trial collects cells at
boundaries 109, 378, 648, 918 and 1185, then wins at 1286. Moving just
the first press to input 35 also wins with the original rules.
