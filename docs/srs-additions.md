# SRS / SDD updates needed

The code implements every message in SRS §2.4. This page lists what the code does
**beyond or differently from** the SRS (Project Document 4) and SDD (Project Document 5),
ready to paste into the next revision. `server/protocol.py` is the source of truth.

## 1. Transport and envelope (add to SRS §2.4)

- Each client opens one WebSocket to `ws://<server>:8765/ws`. The same port serves the
  browser client over HTTP at `http://<server>:8765/`.
- Every message in both directions is one JSON object:
  `{"type": "<messageName>", "payload": { ... }}`.
- Requests the rules do not allow are answered with `invalidAction {reason}` to the sender
  only; the game state is unchanged.

## 2. Messages to add to the interface table (SRS §2.4 / SDD §1.4)

| Direction | Message | Parameters | Description | Sent by |
|---|---|---|---|---|
| Server → Specific Client | lobbyState | players: list of {playerName, character} | Sent when a browser connects so it can show players who joined earlier | Hub.handle() |
| Server → All Clients | characterSelected | playerName, character | A player picked a character; other players' pickers mark it unavailable | GameSession.selectCharacter() |
| Server → All Clients | playerLeft | playerName | A player disconnected. In the lobby they are removed; once the game has started they keep their seat | GameSession.handleDisconnect() |
| Server → All Clients | playerRejoined | playerName | A disconnected player reconnected | GameSession.reconnectPlayer() |
| Server → Specific Client | gameState | see below | Full state for a player who rejoins mid-game (Availability requirement) | GameSession.reconnectPlayer() |

`gameState` payload: `gameStatus`, `playerName`, `character`, `turnOrder` (each player's name,
character, turn order, status and connected flag), `positions` (character → location),
`weaponPositions` (weapon → room),
`hand` (this player's cards only), `currentPlayer`, `hasMoved`, `hasSuggested`,
`moveBySuggestion`, `validMoves` (if it is this player's turn and they have not moved),
`waitingOnDisprove` (name of the player who must disprove, if any), `requestDisprove`
(the suggestion and matching cards, only if **this** player must disprove), `winner` and
`caseFile` (only once the game is finished).

Rejoining reuses `joinGame {playerName}`: if a player with that name is disconnected, the new
connection takes over their seat instead of joining as a new player.

## 3. Parameters that differ from the current table

| Message | SRS says | Implementation |
|---|---|---|
| gameStarted | turnOrder | `turnOrder` is a list of `{name, character, turn_order}` in play order; also `weaponPositions` (weapon → room) for the weapons on the board |
| suggestionMade | player, suspect, weapon, room | Unchanged, but clients also use it to move the named weapon into `room` (no separate weapon message) |
| accusationResult | correct/incorrect, caseFile | `{correct: true/false, caseFile}`; `caseFile` is `null` for a wrong accusation so the solution stays secret while the game continues (it is revealed to everyone in `gameWon`) |
| playerJoined | playerName, character | Sent when the player joins; `character` is `null` until they choose one (then `characterSelected` follows) |

## 4. SDD changes

- **GameSession** gains `handleDisconnect(player)`, `reconnectPlayer(conn, player)`,
  `gameStateFor(player)` and a `winner` attribute. `addPlayer()` reattaches a disconnected
  player by name (already described in SDD §3.3.4) and now sends `gameState`.
- **Hub.handle()** on disconnect: calls `GameSession.handleDisconnect()` instead of removing the
  player, so the seat, cards and position are kept. If no named players remain connected, the
  Hub starts a fresh GameSession.
- Server→client messages to a connection that has just closed are dropped (logged) instead of
  failing the sender's action.
- **GameMap** gains `weaponPositions: Map<String, String>`, `placeWeapons(weapons)` (one weapon
  per random room, called from `startGame()`) and `moveWeapon(weapon, room)` (called from
  `makeSuggestion()`). This implements the "show weapons on the board" feature from the
  Clue-Less spec.
- **Client:** the notebook is a checklist of all 21 cards (own cards and cards shown to the
  player are crossed off automatically) plus free-text notes.

## 5. Glossary fixes (SRS §1)

- **Game Board:** delete "and the Billiard Room and Library are separate squares".
  Suggested: "Clue-Less has no dice. The nine rooms form a 3×3 grid with a hallway between each
  pair of adjacent rooms (12 hallways); the Billiard Room is the center room."
- **Secret Passage:** delete "Your list leaves out the Conservatory." Suggested: "The four corner
  rooms are joined diagonally in pairs: Study ↔ Kitchen and Lounge ↔ Conservatory."
- **Accusation:** an incorrect accusation stops the player from taking turns, but they keep their
  cards and must still disprove suggestions (SDD §4.5); "will not be able to participate in the
  game anymore" overstates it.
