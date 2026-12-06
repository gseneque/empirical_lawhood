# Select the local viewer host

SPDX-License-Identifier: CC-BY-4.0

This configuration selects the initial local viewer.
It contains no private source location or provider credential.
Use the [viewer guide](../../docs/using/live-viewer.md) to prepare its external data directory.

| Selection | Value |
| --- | --- |
| Local host | `127.0.0.1` |
| Port | `8765` |
| Primary pages | `/rubisco`, `/quake` |
| Rubisco source | `gp-coupled-release-20261120` released data and findings |
| Foundations context | Completed FTR-01 record, with its separate substrate and scope |
| Initial Quake state | Unstarted; replace explicitly with the selected recorder release |
| Video selection | The encounter's configured `youtube_video_id`; absent by default |
| Cache and source manifest | Generated outside the checkout by `api.live_view prepare` |

This selection requires no Node build or frontend dependency installation.
The browser loads only the packaged assets, prepared snapshots and selected YouTube player.
Select the public host and permitted fields before external deployment.
