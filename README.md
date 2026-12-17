![steam-sync banner](assets/banner.svg)

# steam-sync

Copies the artwork, titles and collection assignments of your **non-Steam games** from Steam on your desktop to Steam running in Games on Whales (Wolf) on a remote server.

> Only works with games added manually to Steam ("Add a Non-Steam Game"). Games from the Steam store are never touched.

## How it works

```
Artwork and titles:  Desktop Steam --save--> ./data/ --push--> Wolf Steam
Collections:         Desktop Steam --push-collections--> Wolf Steam
```

Everything runs from the desktop. The server is reached over SSH.

## Requirements

- `python3` on the desktop
- `rsync` on both machines
- SSH key access to the server
- The same Steam account logged in on both
- Each game already added as a non-Steam game in Wolf Steam

## Setup

```bash
cp .env.example .env
# edit .env, every variable is explained inside
python3 steam-sync.py check
```

## Game names must match

The script first looks for the same appid on the server. If there isn't one, it matches by name. Capitals, spaces and punctuation are ignored. Everything else must be the same.

| Desktop | Server | Match? |
|---|---|---|
| `Mario Kart 64: Recompiled` | `mario kart 64 recompiled` | Yes |
| `Mario Kart 64: Recompiled` | `Mario Kart 64` | No |

If two server games match the same name, neither is picked.

## Artwork and titles

1. Customize the game in Steam on the desktop.
2. If it's a new game, add it in Wolf Steam first.
3. `python3 steam-sync.py check` to compare both sides. Changes nothing.
4. `python3 steam-sync.py save` to copy artwork and titles into `data/`.
5. Close Steam in Wolf, otherwise it can overwrite the changes.
6. `python3 steam-sync.py push` to send them. Asks first and makes a backup.

The server's title is changed to the desktop title. Small list icons are not synced.

### Output of `check`

| Column | Meaning |
|---|---|
| `STATUS` | `FOUND`: on the desktop and the server. `MISSING`: no unique match on the server |
| `GAME` | Title on the desktop |
| `ART` | Artwork files, desktop/server. Equal counts don't guarantee identical images |
| `ID` | `same`, or `desktop id -> server id` |

## Collections (experimental, not yet tested)

1. Close Steam on the desktop and in Wolf.
2. `python3 steam-sync.py collections` to list both sides.
3. `python3 steam-sync.py push-collections` to see the plan. Answer `y` to apply.

The desktop wins for games on both machines, so they can be **removed** from server collections they aren't in on the desktop. Server-only games stay where they are. Only collections that already exist on the server are updated.

To undo, close Steam in Wolf and copy the backup printed by the command over the server's `localconfig.vdf`.

## Configuration

All configuration lives in `.env` (git-ignored). See `.env.example` for each variable.

## Notes

- `data/` holds your own games and artwork, so it's git-ignored.
- `save` replaces `data/` with what this desktop currently has. On a fresh PC, don't run it before your games are set up there.
- Backups are stored on the server in `~/steam-sync-backups/`.

## Not supported yet

- Creating collections on the server, or syncing shelf order
- Copying game files or Proton prefixes
- Server -> desktop