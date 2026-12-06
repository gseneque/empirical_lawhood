# Native Quake bridge provenance

SPDX-License-Identifier: CC-BY-4.0

The project-authored native bridge, guard, observer and encounter instruments (including `el_timing.c`, `el_stock.c` and `el_present.c`) in this directory are licensed GPL-2.0-or-later, as their file notices state.
They are compiled into selected upstream GPL Quake programs.
The Python installer and patch generator retain their own MPL-2.0 notices.
The complete GPL version 2 text is retained at [GPL-2.0-or-later.txt](../../../LICENSES/GPL-2.0-or-later.txt), copied unchanged from the selected ezQuake source's `LICENSE`.

The [native pin declaration](../../../src/empirical_lawhood/package_data/quake/native-pins.json) identifies each exact upstream repository, commit and license.
The [setup guide](../../../programmes/interactive/quake/workflows/encounter/native-setup.md) records modifications and native ownership.
Upstream copyright and licensing notices remain in the fetched source trees.
The installer preserves those trees and its full build log with the selected installation.
The generated [source census](../../../src/empirical_lawhood/package_data/quake/native-source-census.json) binds the modified native files.

This delivery contains source modifications and acquisition instructions, not native binaries, upstream source repositories or proprietary Quake PAK assets.
The installer obtains KTX's bot routes from the pinned KTX source and records their hashes.
The operator supplies legitimately acquired registered-game assets; those assets retain their original terms.
