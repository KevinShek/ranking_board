# IGDB Ranking Board

This code was made using A.I. with the Intention of making a dashboard for ranking video games I have played from July 2025 to July 2026 using IGDB and PyQt6 library. This dashbaord has simple features such as Search IGDB with autocomplete, drag-and-drop reorder, pull cover art, and export a shareable PNG of the full board.

<p align="center">
<img src="images_readme/dashboard.png" width="640" height="480">
</p>

## Setup (IGDB credentials)

IGDB requires a Twitch developer application (free). Cover image URLs are public once you have an `image_id`, but **search and cover IDs need credentials**.

1. Create a Twitch account and enable two-factor authentication.
2. Register an application at [Twitch Developer Console](https://dev.twitch.tv/console/apps):
   - OAuth Redirect URL: `http://localhost`
   - Client Type: **Confidential**
3. Generate a Client Secret.
4. In this folder:

```bash
cp .env.example .env
```

5. Edit `.env` and set:

```env
IGDB_CLIENT_ID=your_client_id
IGDB_CLIENT_SECRET=your_client_secret
```

Without credentials the app still launches; search/import stay disabled until `.env` is filled in.

## Local run

```bash
cd ranking_board
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Docker

Needs a host X11 display (Linux or WSL2 with WSLg).

```bash
cp .env.example .env
# fill in IGDB_CLIENT_ID and IGDB_CLIENT_SECRET

# allow local Docker clients to use your X display (Linux)
xhost +local:docker

docker compose up --build
```

Volumes:

- `./cache` — downloaded cover art
- `./exports` — saved ranking PNGs
- `./ranking.txt` — sample list for Import

On native Windows Docker Desktop, run an X server (e.g. VcXsrv) or use WSL2 + WSLg.

## Features

- IGDB search autocomplete (debounced) — results go to the **bench**
- Import `example_ranking_import.txt` into the bench (not straight onto the ranking)
- Drag-and-drop between bench and ranking with a drop shadow ghost + insertion indicator
- Rank numbers update live after every reorder
- Export layouts: **Pyramid**, **Classic List**, **Podium**, **Podium Compact**, **Cover Banners**, **Spotlight**, **Cover Grid**
- Export background colors are derived from the top 3 cover arts
- **Preview / Save** and **Preview / Copy** open a preview window first (switch layouts, then save or copy)

## Export Layout

<table>
  <tr>
    <td align="center" valign="bottom"><img src="images_readme/ranking_cover_banner.png" width="256" height="144"><br><b>Cover Banner</b></td>
    <td align="center" valign="bottom"><img src="images_readme/ranking_podium.png" width="256" height="144"><br><b>Podium</b></td>
    <td align="center" valign="bottom"><img src="images_readme/ranking_list.png" width="256" height="144"><br><b>List</b></td>
    <td align="center" valign="bottom"><img src="images_readme/ranking_podium_compact.png" width="256" height="144"><br><b>Podium Compact</b></td>
    <td align="center" valign="bottom"><img src="images_readme/ranking_spotlight.png" width="256" height="144"><br><b>Spotlight</b></td>
  </tr>
  <tr>
    <td align="center" valign="bottom"><img src="images_readme/ranking_grid.png"  height="320"><br><b>Grid</b></td>
    <td align="center" valign="bottom"><img src="images_readme/ranking_pyramid.png"  height="320"><br><b>Pyramid</b></td>
    <td align="center" valign="bottom"></td>
    <td align="center" valign="bottom"></td>
    <td align="center" valign="bottom"></td>
  </tr>
</table>

## Workflow

1. Search or **Import to bench**
2. Drag games from the bench into **Ranking** (or use ↑ / ↓)
3. Reorder the ranking by dragging cards
4. Pick an export layout, then Save / Copy

## Project layout

| Path | Role |
|------|------|
| `main.py` | App entry + main window |
| `config.py` | `.env` loading |
| `igdb_client.py` | Twitch OAuth + IGDB search |
| `cover_cache.py` | Cover download/cache |
| `widgets.py` | Search, bench, and ranking lanes |
| `palette.py` | Top-3 cover color extraction |
| `export.py` | Pyramid / list / podium PNG renderers |
| `Dockerfile` / `docker-compose.yml` | Containerized GUI |

Covers and metadata courtesy of [IGDB](https://www.igdb.com/api).
