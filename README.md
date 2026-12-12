# SJMD — Clue-Less

Target increment: the full Clue-Less game for 2–6 players, each in their own browser.
The server enforces every rule; the browser only displays state and sends requests.

## Architecture

```
 Browser client (client/)  <── JSON over WebSocket (/ws) ──>  Python server (server/)
   index.html   screens + dialogs                               main.py          HTTP for client files + WebSocket endpoint
   client.js    board, hand, game log, rejoin                   hub.py           connections, send / sendToPlayer / broadcast
   style.css                                                    handlers.py      one handler per client->server message
   images/      character, room, weapon art                     game_session.py  turns, suggestions, accusations, rejoin
                                                                game_map.py      board, movement, secret passages
                                                                card_handler.py  deck, case file, dealing, matching
                                                                player.py        per-player state
                                                                protocol.py      message names + envelope
```

The five server classes match the Software Design Document (SDD §3): Hub, Player,
GameSession, GameMap, CardHandler.

Envelope for every message: `{"type": "<messageName>", "payload": {...}}`.
Message names and payloads are listed in `server/protocol.py` (SRS §2.4, plus the
additions in [`docs/srs-additions.md`](docs/srs-additions.md)).

## Setup (one time)

You need **Python 3.10 or newer** and **git**. Check with:

```sh
python3 --version      # Windows: python --version
git --version
```

**1. Get the code**

```sh
# For http
git clone https://github.com/Glqzer/SJMD.git

# Or for ssh
git clone git@github.com:Glqzer/SJMD.git

cd SJMD
```

All commands below are run from inside the `SJMD` folder.

**2. Create a virtual environment.** This is a private folder (`.venv/`) holding the project's
Python packages so nothing is installed system-wide. It is git-ignored; each person makes their own.

| macOS / Linux / WSL | Windows (PowerShell or cmd) |
|---|---|
| `python3 -m venv .venv` | `python -m venv .venv` |

> Ubuntu/Debian/WSL: if this fails with "ensurepip is not available", run
> `sudo apt install python3-venv` and try again.

**3. Install the dependencies**

| macOS / Linux / WSL | Windows |
|---|---|
| `.venv/bin/pip install -r requirements.txt` | `.venv\Scripts\pip install -r requirements.txt` |

## Running

**1. Start the server**

| macOS / Linux / WSL | Windows |
|---|---|
| `.venv/bin/python server/main.py` | `.venv\Scripts\python server\main.py` |

You should see:

```
20:39:57.338  Clue-Less server listening on http://localhost:8765
```

Leave this terminal open — it is the server's log. Stop the server with **Ctrl+C**.

**2. Open the client.** Go to **http://localhost:8765** in a browser. Open it in 2–4 separate
windows or tabs to act as different players. The status line under the title should say
"connected".

**3. Play a game**

1. In each window click **Join Game**, type a different name, pick a character and click
   **Confirm**. Every window's lobby updates.
2. When at least two players have characters, click **Start Game**. Miss Scarlet moves first,
   then the others in character order.
3. On your turn: **Move Character** (click a highlighted space or drag your token), then
   **Make Suggestion** if you entered a room, then **End Turn**. **Make Accusation** works at
   any point in your turn.
4. Everything that happens is listed in each player's **Game Log**. Cards shown to you
   privately are marked 🔒.
5. The server terminal shows each message: `RECV` (from a client), `SEND` (to one client),
   `BCAST` (to all clients). **Developer Tools** at the bottom of the page shows the same
   traffic from that browser's point of view, plus a chat box.

**Rejoining.** Once the game has started, a player who refreshes or loses their connection
keeps their seat. Refreshing the tab rejoins automatically; from a new tab or browser, enter
the same name, pick any character and click **Confirm**. Other players see "disconnected" /
"rejoined" in their log. If it is the missing player's turn (or they must disprove), the game
waits for them.

## Running the tests

From the `SJMD` folder:

| macOS / Linux / WSL | Windows |
|---|---|
| `.venv/bin/python -m unittest discover -s server` | `.venv\Scripts\python -m unittest discover -s server` |

Each file can also be run on its own, e.g. `.venv/bin/python server/test_reconnect.py`.

| File | Covers |
|---|---|
| `test_phase1.py` | the five classes, deck and case file |
| `test_phase2.py` | starting a game over real WebSockets, private dealing, message order |
| `test_movement.py`, `test_phase3.py` | movement rules, hallways, turns |
| `test_phase4.py` | suggestions, disprove order, private card reveal |
| `test_phase5.py` | accusations, elimination, last player wins |
| `test_reconnect.py` | disconnect / rejoin, and that only `client/` files are served |
| `test_weapons.py` | weapon placement and movement |

After pulling new code, restart the server (Ctrl+C, then start it again) and refresh the browser
windows. If `requirements.txt` changed, repeat setup step 3.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'websockets'` | You ran plain `python` instead of the one in `.venv`. Use the exact commands above, or redo setup step 3. |
| `address already in use` / `Errno 98` / `Errno 10048` | A server is already running (maybe in another terminal). Stop it with Ctrl+C, or change `PORT` in `server/main.py`. |
| Browser status says "disconnected" | The server isn't running or was restarted. Start it and refresh the page. |
| `TypeError: unsupported operand type(s) for \|` | Your Python is older than 3.10. Install a newer one. |
| Teammates on other computers can't connect | Expected on most networks. For the demo, run all windows on one machine. |
| "Could not rejoin the previous game" | The server was restarted (or the game ended) while you were away. Join the new game. |

## What works now

- **Lobby:** join with a unique name, pick an available character (taken ones update live in
  every window), host starts with 2–6 players.
- **Setup:** random case file, remaining 18 cards shuffled and dealt privately, all six
  characters placed in their starting hallways (unplayed characters stay on the board).
- **Movement (UC-01):** hallway → one of its two rooms; room → free hallway or secret passage
  (Study ↔ Kitchen, Lounge ↔ Conservatory); one character per hallway; one move per turn;
  a player in a hallway must move.
- **Suggestions (UC-02):** only in a room you entered this turn or were moved into by another
  player's suggestion; the suspect is moved there; players are checked in turn order starting
  to the suggester's left (eliminated players included); the disprover picks which matching
  card to show, and only the suggester sees it.
- **Accusations (UC-03):** any time on your turn; a correct one wins and reveals the case file;
  a wrong one eliminates you (you keep disproving); the last active player wins.
- **Notifications:** every state change is broadcast and listed in each player's Game Log.
- **Weapons on the board** (optional feature in the spec): each weapon starts in a different
  random room and is moved into the room of any suggestion that names it. Hover a weapon
  chip to see its name.
- **Detective Notebook:** a checklist of all 21 cards. Your own cards and cards shown to you
  are crossed off automatically; tick the rest yourself. Checklist and notes survive a refresh.
- **Availability:** players who disconnect mid-game keep their seat and can rejoin
  (see *Rejoining* above).
- Every rule is enforced on the server; illegal requests get an `invalidAction` with a reason.

## Open tasks

**Docs / SRS** — see [`docs/srs-additions.md`](docs/srs-additions.md)
- [ ] Add transport + envelope (JSON over WebSocket) to SRS §2.4
- [ ] Add the messages the code uses that the SRS doesn't list
- [ ] Fix glossary leftovers

**Deliverables**
- [ ] Demo video (narrated, ≤15 min, no code walkthrough): architecture slide → live demo of
  each flow with the server log visible → project status / risks → credits
- [ ] "Lessons learned" write-up (what worked, what didn't, advice for next semester, lessons
  for real projects)
