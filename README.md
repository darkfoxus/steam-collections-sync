# steam-sync

Copies the artwork and titles of your **non-Steam games** from Steam on your desktop to Steam running in Games on Whales (Wolf) on a remote server.

> Only works with games added manually to Steam ("Add a Non-Steam Game"). Games from the Steam store are never touched.

## How it works

```
Desktop Steam  --save-->  ./data/  --push (SSH + rsync)-->  Wolf Steam
```

Everything runs from the desktop. Games are matched by appid, or by name if the appid is different on the server.

## Game names must match

The script first looks for the same appid on the server. If there isn't one, it matches by name.

Capitals, spaces and punctuation are ignored. Everything else must be the same.

| Desktop | Server | Match? |
|---|---|---|
| `Mario Kart 64: Recompiled` | `mario kart 64 recompiled` | Yes |
| `Mario Kart 64: Recompiled` | `Mario Kart 64` | No |

If two server games match the same name, neither is picked and it shows as `MISSING`.

When a game is matched, `push` changes its title on the server to the desktop title.

## Requirements

- `python3` on the desktop
- `rsync` on both machines
- SSH key access to the server
- The same Steam account logged in on both
- The game already added as a non-Steam game in Wolf Steam

## Setup

```bash
cp .env.example .env
# edit .env, every variable is explained inside
python3 steam-sync.py check
```

## Usage

1. Customize the game in Steam on the desktop (artwork, title).
2. If it's a new game, add it in Wolf Steam first.
3. `python3 steam-sync.py check` to compare both sides. Changes nothing.
4. `python3 steam-sync.py save` to copy artwork and titles into `data/`.
5. Close Steam in Wolf, otherwise it can overwrite the changes.
6. `python3 steam-sync.py push` to send them. Asks first and makes a backup.


## Reading the output of `check`

| Column | Meaning |
|---|---|
| `STATUS` | `FOUND`: on the desktop and the server. `MISSING`: no unique match on the server, add it in Wolf Steam first |
| `GAME` | Title on the desktop |
| `ART` | Artwork files, desktop/server. Equal counts don't guarantee identical images |
| `ID` | `same`, or `desktop id -> server id`. Artwork is renamed to the server's id |

## Collections

`python3 steam-sync.py collections` lists both sides.
`python3 steam-sync.py push-collections` copies game assignments from the desktop (not from `data/`).
The desktop wins for games on both machines. New collections and shelf order are not sent.
`push-collections` is experimental and not yet tested.

## Configuration

All configuration lives in `.env` (git-ignored). See `.env.example` for each variable.

## Notes

- `data/` holds your own games and artwork, so it's git-ignored.
- `save` replaces `data/` with what this desktop currently has. On a fresh PC, don't run it before your games are set up there.
- Backups made by `push` and `push-collections` are stored on the server in `~/steam-sync-backups/`.

## Not supported yet

- Creating collections on the server, or syncing shelf order
- Copying game files or Proton prefixes
- Server -> desktop