**The same atomic facts under the four evidence representations (event OVE-eb74a3730f737d47, position change, race Hungaroring_2024). Text is verbatim from the frozen dataset; newlines are shown as ' / '.**

| Evidence representation | Rendered evidence |
| --- | --- |
| Fragmented records | 13:03:14 POSITION NOR 1 / 13:03:14 POSITION PIA 2 / 13:03:15 LAP 1 / 13:03:15 POSITION NOR 2 / 13:03:15 POSITION PIA 1 |
| Grouped snapshots | before: / PIA position=2 / NOR position=1 /  / after: / PIA position=1 / NOR position=2 /  / context: / lap=1 |
| Relational JSON | {"actor":"PIA","counterpart":"NOR","actor_position":{"before":2,"after":1},"counterpart_position":{"before":1,"after":2},"lap":1} |
| Compact DSL | actor=PIA; counterpart=NOR; PIA.pos=2>1; NOR.pos=1>2; lap=1 |
