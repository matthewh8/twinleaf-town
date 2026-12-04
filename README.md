# Twinleaf Town

A browser rebuild of Twinleaf Town from Pokémon Diamond and Pearl, where Opus 5.5 runs the town and orchestrates Claude sessions.

![A walk through the town: Buneary shows the session list, then a resident refuses a correction](docs/demo.gif)

[Watch the demo as MP4](docs/demo.mp4)

## Play

1. Clone this repository.
2. Open `game/index.html` in Chrome.

There is no build step and no dependency.

To serve it over HTTP instead, run `python3 serve.py` and open the address it prints. Do not use `python3 -m http.server`: the page asks for more than 100 scripts at once, that server drops some, and startup stops with "Startup blocked".

## Live agents

When the page is served by `serve.py`, an **Agents** panel below the game starts real Claude Code sessions. Each session becomes a resident on the lower screen (X menu).

- Pick a project (any git repo in `~/code`), describe the task, and press **Start agent**. The server runs `claude -p --model claude-opus-5-5` in that folder, using whatever account `claude` is logged into, so a Pro or Max subscription is used.
- **Reply** continues the same Claude conversation. **Stop** kills it. **Show result** shows the final answer.
- Sessions and logs are kept in `~/.twinleaf/`.
- Agents may read and edit files in their project (`acceptEdits`). Shell commands are refused because headless sessions cannot approve them. Set `TWINLEAF_PERMISSION_MODE=auto` to allow more.
- Other settings: `TWINLEAF_CODE_DIR`, `TWINLEAF_MODEL`, `TWINLEAF_MODEL_LABEL`, `TWINLEAF_MAX_RUNNING` (default 5).

The server only listens on 127.0.0.1. To use it from another device, install Tailscale on both devices, sign in to the same account, and on the server run `tailscale serve --bg 8000`. Then open `https://<pc-name>.<tailnet>.ts.net/` from anywhere. Do not expose it to the public internet: anyone who can open the page can start agents on your computer.

### Install as an app

Open the Tailscale `https://…ts.net/` link (installing needs HTTPS, which Tailscale provides):

- **Windows / Mac (Chrome or Edge):** click the install icon in the address bar, or use the menu and choose *Install Twinleaf Town*. It then opens in its own window and shows up in Start or the Dock.
- **iPhone (Safari):** tap Share, then *Add to Home Screen*.
- **Android (Chrome):** use the menu and choose *Install app*.

The app always loads the live town from your PC. It doesn't keep a copy, so it needs Tailscale connected and the PC running `serve.py`. Otherwise it shows an offline page.

## Controls

| Key | Action |
| --- | --- |
| Arrows or WASD | Move |
| E, Z or Enter | Talk, continue, choose |
| X | Open or close the session list |
| B | Go back |
| Esc | Close a dialogue |

Hold E to make text print faster.

## What you can do

- **Check your sessions.** Buneary is Opus 5.5, the orchestrator. Talk to it and choose "Check my sessions", or press X. The lower screen lists the Claude sessions it runs, each with a one-line update.
- **Meet the sessions.** Pikachu, Psyduck and Pachirisu walk between the houses. Each one is a Claude session and tells you what it is doing.
- **Correct a resident.** Eight people live in the town and its houses. Each one tells you its current task. Your correction types itself on the lower screen. The resident does not take it well.

Every line is hardcoded. The game calls no model and sends nothing out of the browser.

## Change the lines

| What | Where |
| --- | --- |
| Helper names, roles and greetings | `houses` in `game/world.js` |
| The session list | `sessions` in `game/world.js` |
| What you type to each resident | `playerLines` in `game/world.js` |
| Resident lines | `messages[].tokens` in `game/dialogue-data.js` |

Resident lines use the game font and the original text box. A line holds 216 pixels, which is about 36 characters. A page holds two lines. The first page is the task and the second page is the answer. Use `’` for an apostrophe, because the font has no straight quote.

## How it works

The game is plain JavaScript on one canvas. The canvas is 512 by 768 pixels and shows two stacked screens.

- `game/game.js` runs the loop, input, dialogue and the session list.
- `game/source-cpu-renderer.js` draws the town in software from the map data in `game/source-data.js`.
- `game/world.js` holds the helpers, the session list and the typed lines.
- `game/original-dialogue.js` prints resident text one glyph at a time.

Art, fonts and sound data are embedded in the script files, so the folder works offline. The recording of the town theme is not included, so the music track is silent.

## Status

This is an unfinished fan project. The page itself says "fidelity incomplete". It covers the town and the inside of its houses. It is checked in Chromium only, and this repository has no automated tests.

## Credits

Pokémon, Twinleaf Town, and the game's art, maps, music and text belong to Nintendo, Game Freak and Creatures. This project is not affiliated with them or endorsed by them. It includes no ROM. No license is granted for the game's material.
