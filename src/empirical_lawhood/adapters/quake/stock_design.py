# SPDX-License-Identifier: MPL-2.0
"""Preassigned stock worlds. The actor has no access to these assignments."""

import random

PARAMS = dict(
    blocks=6,
    founders=720,
    newcomers=720,
    competitive=1440,
    cadence=0.86,
    decision_seconds=2.0,
    inquiry_horizon=0.64,
    review_worlds=4,
    minimum_opportunities=3,
)


def schedule(seed, disposable=False):
    rng = random.Random(seed)
    specs = []
    for i in range(1, (1 if disposable else PARAMS["blocks"]) + 1):
        group = f"S{i:03}"
        tie = rng.getrandbits(62)
        arms = [
            ("coop", "retained"),
            ("coop", "fresh"),
            ("ffa", "open"),
            ("tdm", "compared"),
        ]
        if not disposable:
            rng.shuffle(arms)
        for mode, arm in arms:
            specs.append(
                dict(
                    tag=f"{group}-{mode}-{arm}",
                    kind="stock18",
                    group=group,
                    mode=mode,
                    arm=arm,
                    map="e1m1" if mode == "coop" else "dm6",
                    tie=tie,
                    allocation=rng.getrandbits(62),
                    side=0,
                )
            )
    return specs


def server_config(mode):
    if mode not in ("coop", "ffa", "tdm"):
        raise ValueError(mode)
    coop, team = mode == "coop", mode == "tdm"
    mapname = "e1m1" if coop else "dm6"
    return f"""hostname "EL stock Quake"
maxclients 8
maxspectators 4
sv_progsname qwprogs
sv_progtype 1
sv_use_internal_cmd_dl 1
sv_speedcheck 1
sv_spectalk 0
sv_cheats 0
pausable 0
set k_mode {2 if team else 3}
set k_matchless {int(not team)}
set k_matchless_countdown 0
set k_matchless_max_idle_time 0
set k_idletime 0
set k_use_matchless_dir 0
set k_no_vote_map 1
set k_allowvoteadmin 0
set k_lockmap 1
set k_defmap {mapname}
set k_defmode ""
set k_fb_enabled {int(not coop)}
set k_fb_autoadd_limit 0
set k_fb_autoremove_at 0
set k_fb_skill 10
set k_fb_options 0
set k_lockmin 2
set k_lockmax 2
set k_membercount 2
set k_count 3
set k_auto_xonx 0
set k_auto_record 0
set el_continuing 1
coop {int(coop)}
deathmatch {0 if coop else 3}
teamplay {2 if team or coop else 0}
skill 1
fraglimit 0
timelimit 0
samelevel 1
sv_demoMaxSize 0
sv_demoMaxDirSize 0
sv_demoDir demos
floodprot 10 1 1
map {mapname}
"""
