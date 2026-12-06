# Encounter 18 · What can inhabitants find out on ordinary Quake maps?

SPDX-License-Identifier: CC-BY-4.0

Can a condition first encountered by one inhabitant become something another can produce, or use, for an experiment of its own? E18 takes that question to an ordinary cooperative level and two competitive games. The players start empty. The map, ordinary other inhabitants and the participants’ earlier choices determine whether an occasion arises. A successor, a resource returning to the map and a teammate’s single letter offer three different tests of the same idea.

| World | What happens in the game | What would make it evidence |
| --- | --- | --- |
| Co-op, E1M1 | A button moves a platform. A different player can be standing on it. Later a newcomer takes the first player’s place. | Identify the press, the former passenger’s later choice to produce the change, and the newcomer’s use of it for a measurement it already had. Compare a second world in which both replacements start empty. |
| Free-for-all, DM6 | One of four players can take armor before someone else returns for it. | An inhabitant witnesses a rival’s take, leaves the site and uses earlier appearances to choose a return before the armor reappears. Check the choices with its last personal pickup and without the timing history. |
| Team deathmatch, DM6 | Two participants share a team. A letter can reach one before it can check a spot itself. | Check what the sender had measured, the letter the receiver got, the choice it changed, and what the receiver subsequently measured. At other randomly allocated sending occasions the wire carries a genuine earlier letter from that sender. |

There are six preassigned blocks. Each contains the two co-op arms, one free-for-all and one team game. Each competitive game has two EL participants and two stock Frogbots. Every world has its own native server, demo and raw ordinary-client streams. The four arms share exploration seeds. Contacts, deaths, replacement people and film cuts remain nested within their world.

## Operating the prepared series

Open three terminals in the desktop login used for commissioning. Mount the archive volume selected during preparation and set `E18_LAUNCH` to the generated launcher in each terminal. Run one of the following lines in each terminal, in order. The client terminal operates both native clients.

```sh
"$E18_LAUNCH" server
"$E18_LAUNCH" client
"$E18_LAUNCH" recorder
```

The recorder opens the first assigned world when both other roles are present. It writes active observations locally, compresses each world to EL, verifies the original bytes by reading them back and releases its local staging files. If the machine or volume stops mid-world, run the same three commands again. Recovery seals the original prefix as interrupted and advances to the next unissued world. A sealed world retains its original disposition. A media-only failure can be retried with the same recorder command after scientific closure.

Open the encounter directory on the selected archive volume. Follow `results/` for closed worlds, `progress.json` for block reviews and `readout.json` for the final census. The recorder edits `reel/show-reel.mp4` from the original multi-view demos. The companion `reel/plan.json` identifies the choice, ordinary camera, clock and native record for each cut. It lists modes lacking usable footage. A commissioning film has its own local archive and visibly labelled footage.

## What EL 1.0.0 gains

The portable procedure is to bind a distinction the participant actually received, the comparison available when it chose, the intervention delivered, and the later observation its choice made possible. This includes a repeat at the measured earlier duration that returns an absence. Native game records separately establish whose contact moved a floor or removed an item. Counts and custody travel with those claims. The server game, actuator repertoire, memory representation and spatial and temporal thresholds define this particular experiment.

A selected sequence can establish that something occurred. Reliability, peer-specific transfer and portability require comparisons across separately inhabited worlds. A failed encounter with little access to the required situation measures opportunity. Release preparation and original scientific results have separate records. [Programme guidance](../../AGENTS.md) · [EL measurement framework](../../../../../paper/manuscript.md) · [Release scope](../../../../../docs/release/1.0.0.md)
