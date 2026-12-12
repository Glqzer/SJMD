// Clue-Less client subsystem: connection + message log.
// All game logic lives on the server; this file only sends and displays messages.

// Message names -- keep in sync with server/protocol.py
const MSG = {
  // Client -> Server
  JOIN_GAME: "joinGame",
  SELECT_CHARACTER: "selectCharacter",
  START_GAME: "startGame",
  MOVE_REQUEST: "moveRequest",
  MAKE_SUGGESTION: "makeSuggestion",
  DISPROVE_RESPONSE: "disproveResponse",
  MAKE_ACCUSATION: "makeAccusation",
  END_TURN: "endTurn",
  CHAT_MESSAGE: "chatMessage",
};

// Server -> specific client messages, used to colour the log (private vs broadcast).
const PRIVATE_TYPES = new Set([
  "dealtHand", "yourTurn", "requestDisprove", "cardShown", "accusationResult", "invalidAction",
]);

const logEl = document.getElementById("log");
const statusEl = document.getElementById("status");
const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);

function logLine(text, cls) {
  const line = document.createElement("div");
  line.className = cls;
  line.textContent = `${new Date().toLocaleTimeString()}  ${text}`;
  logEl.appendChild(line);
  logEl.scrollTop = logEl.scrollHeight;
}

// Local UI state. The server still decides whether actions are valid.
const nameInput = document.getElementById("name");
const confirmButton = document.getElementById("join");
const cards = [...document.querySelectorAll("#character-buttons button")];
const selectionMessage = document.getElementById("selection-message");
const lobbyMessage = document.getElementById("lobby-message");
const startButton = document.getElementById("start-game");
const players = new Map();
let selectedCharacter = null;
let joinedName = null;
let pending = null;
let starting = false;
let currentScreen = "welcome-screen";

function send(type, payload = {}) {
  if (ws.readyState !== WebSocket.OPEN) return false;
  ws.send(JSON.stringify({ type, payload }));
  logLine(`SENT     ${type} ${JSON.stringify(payload)}`, "out");
  return true;
}

function showScreen(screenId) {
  for (const id of ["welcome-screen", "character-screen", "instructions-screen", "lobby-screen", "game-screen", "result-screen"]) {
    document.getElementById(id).hidden = id !== screenId;
  }
  // Each screen starts at the top; otherwise the board can open half scrolled off-screen.
  if (screenId !== currentScreen) window.scrollTo(0, 0);
  currentScreen = screenId;
}

function message(el, text, error = false) {
  el.textContent = text;
  el.classList.toggle("error", error);
}

function characterName(value) {
  return cards.find(card => card.dataset.character === value)?.querySelector(".character-name").textContent || value || "Choosing character…";
}

function renderSelection() {
  for (const card of cards) {
    const value = card.dataset.character;
    const taken = [...players.values()].some(p => p.character === value && p.name !== joinedName);
    const selected = selectedCharacter === value && !taken;
    card.disabled = taken || !!pending;
    card.classList.toggle("selected", selected);
    card.setAttribute("aria-pressed", String(selected));
    card.querySelector(".character-status").textContent = taken ? "Unavailable" : selected ? "Selected" : "Available";
    if (taken && selectedCharacter === value && !pending) selectedCharacter = null;
  }
  confirmButton.disabled = !nameInput.value.trim() || !selectedCharacter || !!pending || ws.readyState !== WebSocket.OPEN;
  nameInput.disabled = !!pending || !!joinedName;
  document.getElementById("back-to-welcome").disabled = !!pending || !!joinedName;
}

function renderLobby() {
  const list = document.getElementById("lobby-players");
  list.replaceChildren();
  const roster = [...players.values()];
  document.getElementById("player-count").textContent = `${roster.length} / 6 Players`;
  for (let i = 0; i < 6; i++) {
    const player = roster[i];
    const slot = document.createElement("div");
    slot.className = "lobby-player" + (player ? "" : " empty");
    const title = document.createElement("strong");
    title.textContent = player ? `${player.name}${player.name === joinedName ? " (You)" : ""}` : `Waiting for Player ${i + 1}`;
    const detail = document.createElement("p");
    detail.textContent = player ? characterName(player.character) : "Empty slot";
    slot.append(title, detail);
    list.appendChild(slot);
  }
  const ready = roster.length >= 2 && roster.length <= 6 && roster.every(p => p.character);
  startButton.disabled = !ready || starting || ws.readyState !== WebSocket.OPEN;
}

function updatePlayer(payload) {
  const name = payload.playerName || payload.name;
  if (!name) return;
  const previous = players.get(name) || { name, character: null };
  if (payload.character !== undefined) previous.character = payload.character;
  players.set(name, previous);
}

// Rejoining: once a game starts, this tab remembers the player's name so a
// refresh or dropped connection can reattach to the same seat (SRS Availability).
const REJOIN_KEY = "clueless.rejoinName";
const REJOIN_ATTEMPTS = 6;  // ~5 s: the server may not have noticed the old connection closing yet
let rejoining = false, rejoinAttempts = 0;
function storage(fn) { try { return fn(window.sessionStorage); } catch { return null; } }
function saveRejoin(name) { storage(s => s.setItem(REJOIN_KEY, name)); }
function clearRejoin() { storage(s => s.removeItem(REJOIN_KEY)); }
function tryRejoin() {
  const name = storage(s => s.getItem(REJOIN_KEY));
  if (!name || ws.readyState !== WebSocket.OPEN) { rejoining = false; return; }
  rejoining = true;
  rejoinAttempts++;
  statusEl.textContent = "rejoining game…";
  send(MSG.JOIN_GAME, { playerName: name });
}

ws.onopen = () => {
  statusEl.textContent = "connected";
  tryRejoin();
  renderSelection();
  renderLobby();
  renderGame();
};
ws.onclose = () => {
  statusEl.textContent = "disconnected";
  pending = null;
  starting = false;
  message(selectionMessage, "Connection closed. Refresh to reconnect.", true);
  message(lobbyMessage, "Connection closed. Refresh to reconnect.", true);
  if (gameStarted && !gameFinished) {
    gameMessage("Connection lost. Refresh the page to rejoin the game.", true);
    addEvent("Connection to the server was lost. Refresh to rejoin.", "alert");
  }
  renderSelection();
  renderLobby();
  renderGame();
};

ws.onmessage = (event) => {
  const { type, payload = {} } = JSON.parse(event.data);
  const isPrivate = PRIVATE_TYPES.has(type);
  logLine(`${isPrivate ? "PRIVATE " : "BCAST   "} ${type} ${JSON.stringify(payload)}`,
          type === "invalidAction" ? "error" : isPrivate ? "private" : "broadcast");

  switch (type) {
    case "playerJoined":
    case "characterSelected": {
      updatePlayer(payload);
      const name = payload.playerName || payload.name;
      if (rejoining && type === "playerJoined" && name === storage(s => s.getItem(REJOIN_KEY))) {
        // The old game is gone (server restarted), so the server put us in the new lobby.
        rejoining = false;
        clearRejoin();
        statusEl.textContent = "connected";
        joinedName = name;
        nameInput.value = name;
        showScreen("character-screen");
        message(selectionMessage, "The previous game has ended. Choose a character to join the new game.");
        break;
      }
      // The server answers joinGame with playerJoined, then selectCharacter with characterSelected.
      // Wait for the join acknowledgment before sending the character request.
      if (pending && name === pending.name) {
        if (type === "playerJoined" && pending.stage === "join") {
          joinedName = pending.name;
          pending.stage = "character";
          send(MSG.SELECT_CHARACTER, { character: pending.character });
        } else if (pending.stage === "character" && payload.character === pending.character) {
          pending = null;
          message(selectionMessage, "");
          message(lobbyMessage, "Waiting for players to select characters.");
          showScreen("lobby-screen");
        }
      }
      break;
    }
    // Optional full roster / departure messages for future server integration.
    case "lobbyState":
      if (Array.isArray(payload.players)) {
        players.clear();
        payload.players.forEach(updatePlayer);
      }
      break;
    case "playerLeft": {
      const name = payload.playerName || payload.name;
      players.delete(name);
      const player = gamePlayers.find(p => p.name === name);
      if (gameStarted && player) {
        player.disconnected = true;
        if (!gameFinished) addEvent(`${name} disconnected. They can rejoin by entering the same name.`, "alert");
      }
      break;
    }
    case "playerRejoined": {
      const player = gamePlayers.find(p => p.name === payload.playerName);
      if (player) player.disconnected = false;
      if (gameStarted && payload.playerName !== joinedName) addEvent(`${payload.playerName} rejoined the game.`);
      break;
    }
    case "gameState":
      restoreGame(payload);
      break;
    case "invalidAction":
      if (rejoining) {
        if (rejoinAttempts < REJOIN_ATTEMPTS) {
          // After a refresh the server may still think our old connection is open.
          setTimeout(tryRejoin, 1000);
        } else {
          rejoining = false;
          clearRejoin();
          statusEl.textContent = "connected";
          showScreen("character-screen");
          message(selectionMessage, `Could not rejoin the previous game: ${payload.reason || "not allowed"}.`, true);
        }
      } else if (pending) {
        pending = null;
        message(selectionMessage, payload.reason || "Action not allowed.", true);
      } else if (currentScreen === "lobby-screen") {
        starting = false;
        message(lobbyMessage, payload.reason || "Action not allowed.", true);
      } else if (currentScreen === "character-screen") {
        message(selectionMessage, payload.reason || "Action not allowed.", true);
      } else if (gameStarted) {
        if (pendingGameAction === "disprove") message(document.getElementById("disprove-message"), payload.reason || "Invalid card.", true);
        gameMessage(payload.reason || "Action not allowed.", true);
        pendingGameAction = null;
      }
      break;
    case "gameStarted": {
      starting = false;
      if (!joinedName || currentScreen !== "lobby-screen") break;
      gameStarted = true;
      gameFinished = false;
      gamePlayers = Array.isArray(payload.turnOrder) ? payload.turnOrder.map(normalizePlayer) : [];
      if (!gamePlayers.length) gamePlayers = [...players.values()].map(normalizePlayer);
      // The design specifies these initial positions; later server updates override them.
      positions = new Map(Object.entries(STARTING_POSITIONS));
      weaponPositions = new Map(Object.entries(payload.weaponPositions || {}));
      resetChecklist();
      movedBySuggestion = false;
      currentTurnName = null;
      validMoves = [];
      saveRejoin(joinedName);
      $("notes").value = "";
      storage(s => s.removeItem("clueless.notes"));
      $("event-log").replaceChildren();
      addEvent("Game started. Turn order: " + gamePlayers.map(p => `${p.name} (${characterName(p.character)})`).join(", ") + ".", "turn");
      gameMessage("Waiting for turn information…");
      showScreen("game-screen");
      break;
    }
    case "dealtHand":
      hand = Array.isArray(payload.cards) ? payload.cards : [];
      renderHand();
      markHand();
      break;
    case "chatBroadcast":
      if (gameStarted) addEvent(`💬 ${payload.sender}: ${payload.text}`);
      break;
    case "yourTurn":
      currentTurnName = joinedName;
      validMoves = Array.isArray(payload.validMoves) ? payload.validMoves : [];
      movedThisTurn = false;
      suggestedThisTurn = false;
      gameMessage("Your turn!");
      break;
    case "turnChanged":
      if (currentTurnName === joinedName) movedBySuggestion = false;
      currentTurnName = playerNameOf(payload.player);
      validMoves = [];
      movedThisTurn = false;
      suggestedThisTurn = false;
      moving = false;
      waitingForDisprove = false;
      if (pendingGameAction === "end") pendingGameAction = null;
      gameMessage("Current turn: " + (currentTurnName || "Player"));
      addEvent(currentTurnName === joinedName ? "It is your turn." : `It is ${currentTurnName}'s turn.`, "turn");
      break;
    case "characterMoved":
      if (payload.character && payload.location) {
        positions.set(String(payload.character).toLowerCase(), payload.location);
        addEvent(`${characterName(String(payload.character).toLowerCase())} moved to ${placeName(payload.location)}.`);
        if (String(payload.character).toLowerCase() === selectedCharacter && pendingGameAction === "move") {
          movedThisTurn = true; movedBySuggestion = false; validMoves = []; moving = false; pendingGameAction = null;
        }
      }
      break;
    case "suggestionMade":
      if (payload.weapon && payload.room) weaponPositions.set(payload.weapon, payload.room);
      addEvent(`${who(payload.player)} suggested ${displayCard(String(payload.suspect).toLowerCase())} with the ${displayCard(payload.weapon)} in the ${displayCard(payload.room)}.`);
      if (playerNameOf(payload.player) !== joinedName && String(payload.suspect).toLowerCase() === selectedCharacter) movedBySuggestion = true;
      if (playerNameOf(payload.player) === joinedName) {
        suggestedThisTurn = true;
        pendingGameAction = null;
        waitingForDisprove = true;
        gameMessage("Suggestion submitted. Checking opposing players…");
        // The server may emit cannotDisprove for every opponent, or suggestionDisproved.
        checkedDisprovers.clear();
      }
      break;
    case "cannotDisprove":
      addEvent(`${who(payload.player)} could not disprove the suggestion.`);
      if (waitingForDisprove) {
        const name = playerNameOf(payload.player);
        if (name && name !== joinedName) checkedDisprovers.add(name);
        if (checkedDisprovers.size >= Math.max(0, gamePlayers.length - 1)) {
          waitingForDisprove = false;
          gameMessage("No player could disprove your suggestion.");
        }
      }
      break;
    case "requestDisprove":
      addEvent("You must choose a card to disprove the suggestion.", "private");
      openDisprove(payload);
      break;
    case "cardShown":
      gameMessage(`${playerNameOf(payload.shownBy) || "An opponent"} showed you: ${displayCard(payload.card)}.`);
      addEvent(`🔒 ${playerNameOf(payload.shownBy) || "An opponent"} showed you: ${displayCard(payload.card)} (only you can see this).`, "private");
      markCard(payload.card, `shown by ${playerNameOf(payload.shownBy) || "opponent"}`);
      break;
    case "suggestionDisproved":
      addEvent(`${who(payload.disprovingPlayer)} disproved the suggestion.`);
      waitingForDisprove = false;
      if (pendingGameAction === "disprove") { pendingGameAction = null; closeDialog("disprove-dialog"); }
      break;
    case "accusationMade":
      gameMessage(`${playerNameOf(payload.player)} accused ${displayCard(payload.suspect)} with ${displayCard(payload.weapon)} in ${displayCard(payload.room)}.`);
      addEvent(`${who(payload.player)} accused ${displayCard(payload.suspect)} with the ${displayCard(payload.weapon)} in the ${displayCard(payload.room)}!`, "alert");
      break;
    case "accusationResult": {
      pendingGameAction = null;
      const result = payload.correct ?? payload.result;
      const correct = result === true || result === "correct";
      const incorrect = result === false || result === "incorrect";
      if (correct || incorrect) {
        if (incorrect) eliminated = true;
        if (correct) gameFinished = true;
        showResult(correct ? "correct" : "incorrect", payload.caseFile);
      } else gameMessage("Accusation result received; check the developer log.");
      break;
    }
    case "playerEliminated": {
      const name = playerNameOf(payload.player);
      const player = gamePlayers.find(p => p.name === name);
      if (player) player.eliminated = true;
      if (name === joinedName) eliminated = true;
      addEvent(name === joinedName
        ? "You made a wrong accusation and are eliminated (you still disprove suggestions)."
        : `${name} made a wrong accusation and is eliminated (they still disprove suggestions).`, "alert");
      break;
    }
    case "gameWon":
      gameFinished = true;
      pendingGameAction = null;
      clearRejoin();
      const winner = playerNameOf(payload.player);
      addEvent(`🏆 ${who(winner)} won! Solution: ${(payload.caseFile || []).map(displayCard).join(", ")}.`, "turn");
      showResult(winner === joinedName ? (resultMode === "correct" ? "correct" : "winner") : "ended", payload.caseFile, winner);
      break;
  }
  renderSelection();
  renderLobby();
  renderGame();
};

// Navigation is local; choosing a card does not contact the server.
document.getElementById("show-character-screen").onclick = () => showScreen("character-screen");
document.getElementById("back-to-welcome").onclick = () => showScreen("welcome-screen");
document.getElementById("how-to-play").onclick = () => showScreen("instructions-screen");
document.getElementById("instructions-back").onclick = () => showScreen("welcome-screen");
for (const card of cards) {
  card.onclick = () => {
    selectedCharacter = card.dataset.character;
    message(selectionMessage, "");
    renderSelection();
  };
}
nameInput.addEventListener("input", renderSelection);
confirmButton.onclick = () => {
  const name = nameInput.value.trim();
  if (!name || !selectedCharacter || pending) return;
  if (ws.readyState !== WebSocket.OPEN) {
    message(selectionMessage, "Not connected to the server.", true);
    return;
  }
  if (!joinedName && players.has(name)) {
    message(selectionMessage, "Choose a different player name.", true);
    return;
  }
  pending = { name, character: selectedCharacter, stage: joinedName ? "character" : "join" };
  message(selectionMessage, "Confirming your selection…");
  renderSelection();
  if (joinedName) send(MSG.SELECT_CHARACTER, { character: selectedCharacter });
  else send(MSG.JOIN_GAME, { playerName: name });
};
startButton.onclick = () => {
  if (startButton.disabled) return;
  starting = send(MSG.START_GAME);
  if (starting) message(lobbyMessage, "Starting game…");
  renderLobby();
};
document.getElementById("leave-lobby").onclick = () => {
  // Current server has no leaveGame message. Reopening disconnects this socket.
  ws.close();
  location.reload();
};
document.getElementById("send-chat").onclick = () => {
  const input = document.getElementById("chat");
  const text = input.value.trim();
  if (text && send(MSG.CHAT_MESSAGE, { text })) input.value = "";
};

// Gameplay presentation. The server remains the authority for every action.
const ROOMS = [["Study", "Hall", "Lounge"], ["Library", "Billiard Room", "Dining Room"], ["Conservatory", "Ballroom", "Kitchen"]];
const WEAPONS = ["Candlestick", "Knife", "Lead Pipe", "Revolver", "Rope", "Wrench"];
const STARTING_POSITIONS = {scarlet:"Hall–Lounge", mustard:"Lounge–Dining Room", white:"Ballroom–Kitchen", green:"Conservatory–Ballroom", peacock:"Library–Conservatory", plum:"Study–Library"};
const COLORS = {scarlet:"#b94545", mustard:"#987100", white:"#777", green:"#47875c", peacock:"#427eae", plum:"#8c61a4"};
const WEAPON_IMAGES = {"Candlestick":"candlestick", "Knife":"knife", "Lead Pipe":"pipe", "Revolver":"revolver", "Rope":"rope", "Wrench":"wrench"};
let weaponPositions = new Map();  // weapon -> room; set at game start, moved by suggestions
const $ = id => document.getElementById(id);
let gameStarted = false, gameFinished = false, eliminated = false, gamePlayers = [], currentTurnName = null;
let positions = new Map(), validMoves = [], hand = [], moving = false, movedThisTurn = false, suggestedThisTurn = false;
let movedBySuggestion = false;
let pendingGameAction = null, waitingForDisprove = false, selectedDisprove = null;
const checkedDisprovers = new Set();
let resultMode = null, resultCase = null;
const spaces = new Map();
function playerNameOf(p) { return typeof p === "string" ? p : p?.name || p?.playerName || null; }
function normalizePlayer(p) { const name = playerNameOf(p); return {name, character: (p?.character || players.get(name)?.character || "").toLowerCase(), eliminated: String(p?.status || "").toLowerCase() === "eliminated", disconnected: p?.connected === false}; }
function who(p) { const name = playerNameOf(p); return name && name === joinedName ? "You" : name || "A player"; }
function placeName(location) { return ROOMS.flat().includes(location) ? `the ${location}` : `the ${location} hallway`; }
function addEvent(text, kind = "") {
  const list = $("event-log");
  const li = document.createElement("li");
  li.className = kind;
  li.textContent = text;
  list.appendChild(li);
  while (list.children.length > 200) list.firstChild.remove();
  list.scrollTop = list.scrollHeight;
}
// Rebuild the game screen from a gameState snapshot after rejoining.
function restoreGame(s) {
  rejoining = false;
  statusEl.textContent = "connected";
  pending = null;
  joinedName = s.playerName;
  selectedCharacter = s.character;
  saveRejoin(joinedName);
  gameStarted = true;
  gameFinished = s.gameStatus === "Finished";
  gamePlayers = Array.isArray(s.turnOrder) ? s.turnOrder.map(normalizePlayer) : [];
  eliminated = gamePlayers.find(p => p.name === joinedName)?.eliminated || false;
  positions = new Map(Object.entries(s.positions || {}));
  weaponPositions = new Map(Object.entries(s.weaponPositions || {}));
  hand = Array.isArray(s.hand) ? s.hand : [];
  renderHand();
  markHand();
  currentTurnName = s.currentPlayer;
  movedThisTurn = !!s.hasMoved;
  suggestedThisTurn = !!s.hasSuggested;
  movedBySuggestion = !!s.moveBySuggestion;
  validMoves = Array.isArray(s.validMoves) ? s.validMoves : [];
  moving = false;
  pendingGameAction = null;
  waitingForDisprove = currentTurnName === joinedName && !!s.waitingOnDisprove;
  checkedDisprovers.clear();
  showScreen("game-screen");
  $("event-log").replaceChildren();
  addEvent("You rejoined the game. Earlier events are not shown.", "turn");
  if (s.waitingOnDisprove) addEvent(`Waiting for ${who(s.waitingOnDisprove)} to disprove a suggestion.`);
  gameMessage(currentTurnName === joinedName ? "Your turn!" : `Current turn: ${currentTurnName}`);
  if (s.requestDisprove) openDisprove(s.requestDisprove);
  if (gameFinished) showResult(s.winner === joinedName ? "winner" : "ended", s.caseFile, s.winner);
}
function displayCard(card) { return typeof card === "string" ? characterName(card) : card?.name || card?.value || JSON.stringify(card); }
function gameMessage(text, error=false) { message($("game-message"), text, error); }
function normalizeLocation(value) { return String(value || "").toLowerCase().replace(/[–—_-]/g," ").replace(/\s+/g," ").trim(); }
function locationKey(value) {
  const key = normalizeLocation(value);
  for (const [id, space] of spaces) {
    if (normalizeLocation(id) === key || (space.ends && normalizeLocation([...space.ends].reverse().join("–")) === key)) return id;
  }
  return null;
}
function ownLocation() { return locationKey(positions.get(selectedCharacter)); }
function ownTurn() { return gameStarted && !gameFinished && !eliminated && currentTurnName === joinedName && !!joinedName && ws.readyState === WebSocket.OPEN; }
function moveValue(id) { return validMoves.find(v => locationKey(v) === id); }
function addSpace(id, row, col, ends=null) {
  const el = document.createElement("div");
  el.className = "board-space" + (ends ? " hallway" + (row%2===0 ? " vertical" : "") : " room");
  if (!ends) el.dataset.room = id;
  el.style.gridRow = row; el.style.gridColumn = col;
  el.tabIndex = 0; el.setAttribute("aria-label", id); el.title = id;
  if (!ends) { const title = document.createElement("span"); title.textContent = id; el.appendChild(title); }
  const tokens = document.createElement("div"); tokens.className = "board-tokens"; el.appendChild(tokens);
  spaces.set(id,{el,tokens,ends});
  el.onclick = () => { if (moving) requestMove(id); };
  el.onkeydown = e => { if (moving && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); requestMove(id); } };
  el.ondragover = e => { if (ownTurn() && !pendingGameAction && !movedThisTurn && moveValue(id)) e.preventDefault(); };
  el.ondrop = e => { e.preventDefault(); if (e.dataTransfer.getData("text/plain") === selectedCharacter) requestMove(id); };
  $("board").appendChild(el);
}
function buildBoard() {
  for(let r=0;r<3;r++) for(let c=0;c<3;c++) {
    const room=ROOMS[r][c]; addSpace(room,r*2+1,c*2+1);
    if(c<2) { const ends=[room,ROOMS[r][c+1]]; addSpace(ends.join("–"),r*2+1,c*2+2,ends); }
    if(r<2) { const ends=[room,ROOMS[r+1][c]]; addSpace(ends.join("–"),r*2+2,c*2+1,ends); }
  }
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"); svg.setAttribute("viewBox","0 0 100 100"); svg.setAttribute("preserveAspectRatio","none"); svg.setAttribute("class","passage-lines"); svg.innerHTML='<path d="M 14 14 L 86 86 M 86 14 L 14 86" fill="none" stroke="#777" stroke-width="0.7" stroke-dasharray="3 2"/>'; $("board").prepend(svg);
}
function renderHand() {
  $("hand").replaceChildren();
  if (!hand.length) { $("hand").textContent = "Waiting for cards…"; return; }
  for (const card of hand)
    {
        const el = document.createElement("div");
        el.className="hand-card";
        el.dataset.card = typeof card === "string" ? card: (card?.value || card?.name || "");
        el.textContent=displayCard(card);
        $("hand").appendChild(el);
    }
}
function renderGame() {
  if (!gameStarted) return;
  const canAct = ownTurn() && !pendingGameAction && !waitingForDisprove;
  for (const [id, space] of spaces) { space.tokens.replaceChildren(); space.el.classList.toggle("valid", canAct && moving && !!moveValue(id)); }
  for (const [character, location] of positions) {
    const space=spaces.get(locationKey(location)); if (!space) continue;
    const token=document.createElement("button"); token.type="button"; token.className="token"+(character===selectedCharacter?" own":""); token.textContent=character[0].toUpperCase(); token.title=characterName(character); token.setAttribute("aria-label",characterName(character)); token.style.background=COLORS[character]||"#555";
    token.draggable=canAct && !movedThisTurn && character===selectedCharacter && validMoves.length>0;
    token.ondragstart=e=>{e.dataTransfer.setData("text/plain",character); moving=true; for(const [id,s] of spaces) s.el.classList.toggle("valid",!!moveValue(id));};
    token.ondragend=()=>{moving=false;renderGame();}; space.tokens.appendChild(token);
  }
  for (const [weapon, room] of weaponPositions) {
    const space = spaces.get(locationKey(room)); if (!space) continue;
    const chip = document.createElement("span");
    chip.className = "weapon-token";
    chip.title = weapon;
    chip.setAttribute("role", "img");
    chip.setAttribute("aria-label", `${weapon} in the ${room}`);
    if (WEAPON_IMAGES[weapon]) chip.style.backgroundImage = `url("images/weapons/${WEAPON_IMAGES[weapon]}.webp")`;
    space.tokens.appendChild(chip);
  }
  const list=$("turn-order"); list.replaceChildren();
  for(const player of gamePlayers) { const li=document.createElement("li"); li.textContent=`${player.name || "Player"} — ${characterName(player.character)}${player.name===joinedName?" (You)":""} · ${player.eliminated?"Eliminated":player.name===currentTurnName?"Current turn":"Waiting"}${player.disconnected?" (disconnected)":""}`; li.classList.toggle("current",player.name===currentTurnName); li.classList.toggle("disconnected",!!player.disconnected); list.appendChild(li); }
  $("move-character").disabled=!canAct||movedThisTurn||!validMoves.length;
  $("make-suggestion").disabled=!canAct||suggestedThisTurn||!ROOMS.flat().includes(ownLocation())||!(movedThisTurn||movedBySuggestion);
  $("make-accusation").disabled=!canAct;
  $("end-turn").disabled=!canAct||(!movedThisTurn&&!ROOMS.flat().includes(ownLocation()));
  $("reveal-card").disabled=selectedDisprove===null||!!pendingGameAction||ws.readyState!==WebSocket.OPEN;
}
function requestMove(id) {
  const destination=moveValue(id); if(!ownTurn()||pendingGameAction||movedThisTurn||!destination)return;
  if(send(MSG.MOVE_REQUEST,{destination})){pendingGameAction="move";moving=false;gameMessage("Move requested…");renderGame();}
}
function fillSelect(id, options, prompt) { const el=$(id); el.replaceChildren(new Option(prompt,"")); for(const [value,label] of options)el.add(new Option(label,value)); }
function closeDialog(id) { if($(id).open)$(id).close(); }
function openDialog(id) { if(!$(id).open)$(id).showModal(); }
function openDisprove(payload) {
  const suggestion=payload.suggestion; const parts=Array.isArray(suggestion)?suggestion:[suggestion?.suspect,suggestion?.weapon,suggestion?.room];
  $("suggestion-details").textContent=`Suspect: ${displayCard(parts[0])} · Weapon: ${displayCard(parts[1])} · Room: ${displayCard(parts[2])}`;
  selectedDisprove=null; const area=$("matching-cards");area.replaceChildren();
  for(const card of Array.isArray(payload.matchingCards)?payload.matchingCards:[])
    {
        const el=document.createElement("button");
        el.type="button";
        el.className="hand-card";
        el.dataset.card = typeof card === "string" ? card: (card?.value || card?.name || "");
        el.textContent=displayCard(card);
        el.onclick=()=>{
            selectedDisprove=card;
            for(const child of area.children)child.classList.toggle("selected",child===el);
            renderGame();
        };
        area.appendChild(el);
    }
  message($("disprove-message"),""); closeDialog("suggestion-dialog");closeDialog("accusation-dialog");if(currentScreen==="result-screen"&&!gameFinished)showScreen("game-screen");openDialog("disprove-dialog");
}
function showResult(mode, caseFile, winner) {
  resultMode=mode;resultCase=caseFile; for(const id of ["suggestion-dialog","accusation-dialog","disprove-dialog"])closeDialog(id);
  $("result-icon").textContent=mode==="incorrect"?"❌":"🏆";
  $("result-title").textContent=mode==="correct"?"Correct Accusation":mode==="incorrect"?"Incorrect Accusation":mode==="winner"?"You Win!":"Game Over";
  $("result-text").textContent=mode==="correct"?"You win! The game ends.":mode==="incorrect"?"You cannot take further turns, but must still disprove suggestions.":mode==="winner"?"You are the last active player. The game ends.":`${winner||"Another player"} won the game.`;
  $("result-button").textContent=mode==="incorrect"?"View Game":"Game Results";$("result-details").hidden=true;showScreen("result-screen");
}
buildBoard();
const suspectOptions=cards.map(c=>[c.dataset.character,characterName(c.dataset.character)]);
const weaponOptions=WEAPONS.map(w=>[w,w]);
for(const id of ["suggestion-suspect","accusation-suspect"])fillSelect(id,suspectOptions,"Select a suspect");
for(const id of ["suggestion-weapon","accusation-weapon"])fillSelect(id,weaponOptions,"Select a weapon");
fillSelect("accusation-room",ROOMS.flat().map(r=>[r,r]),"Select room");
for(const button of document.querySelectorAll("[data-close]"))button.onclick=()=>closeDialog(button.dataset.close);
$("move-character").onclick=()=>{moving=!moving;gameMessage(moving?"Choose a highlighted destination or drag your character.":"Your turn.");renderGame();};
$("notebook-button").onclick=()=>{$("notebook").hidden=!$("notebook").hidden;};
// Detective notebook: one checkbox per card. `checklist` maps card -> reason
// ("" when ticked by hand). Kept in this tab's sessionStorage so it survives a rejoin.
const CHECKLIST_KEY = "clueless.checklist";
let checklist = {};
try { checklist = JSON.parse(storage(s => s.getItem(CHECKLIST_KEY)) || "{}") || {}; } catch { checklist = {}; }
function saveChecklist() { storage(s => s.setItem(CHECKLIST_KEY, JSON.stringify(checklist))); }
function renderChecklist() {
  const groups = [["Suspects", cards.map(c => c.dataset.character)], ["Weapons", WEAPONS], ["Rooms", ROOMS.flat()]];
  const root = $("checklist"); root.replaceChildren();
  for (const [title, items] of groups) {
    const box = document.createElement("fieldset");
    const legend = document.createElement("legend"); legend.textContent = title; box.appendChild(legend);
    for (const card of items) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox"; input.checked = card in checklist; input.dataset.card = card;
      input.onchange = () => { if (input.checked) checklist[card] = ""; else delete checklist[card]; saveChecklist(); renderChecklist(); };
      const name = document.createElement("span"); name.textContent = displayCard(card);
      label.append(input, name);
      if (checklist[card]) { const why = document.createElement("small"); why.textContent = checklist[card]; label.appendChild(why); }
      label.classList.toggle("crossed", card in checklist);
      box.appendChild(label);
    }
    root.appendChild(box);
  }
}
function markCard(card, reason) { if (typeof card === "string") { checklist[card] = reason; saveChecklist(); renderChecklist(); } }
function markHand() { for (const card of hand) if (typeof card === "string") checklist[card] = "your card"; saveChecklist(); renderChecklist(); }
function resetChecklist() { checklist = {}; saveChecklist(); renderChecklist(); }
renderChecklist();
// Keep notebook notes across a refresh/rejoin in this tab.
$("notes").value = storage(s => s.getItem("clueless.notes")) || "";
$("notes").addEventListener("input", () => storage(s => s.setItem("clueless.notes", $("notes").value)));
$("make-suggestion").onclick=()=>{$("suggestion-room").value=ownLocation()||"";openDialog("suggestion-dialog");};
$("make-accusation").onclick=()=>openDialog("accusation-dialog");
$("suggestion-form").onsubmit=e=>{e.preventDefault();if(!ownTurn()||pendingGameAction||waitingForDisprove||suggestedThisTurn||!(movedThisTurn||movedBySuggestion)||!ROOMS.flat().includes(ownLocation()))return;if(send(MSG.MAKE_SUGGESTION,{suspect:$("suggestion-suspect").value,weapon:$("suggestion-weapon").value})){pendingGameAction="suggestion";closeDialog("suggestion-dialog");gameMessage("Suggestion requested…");renderGame();}};
$("accusation-form").onsubmit=e=>{e.preventDefault();if(!ownTurn()||pendingGameAction||waitingForDisprove)return;if(send(MSG.MAKE_ACCUSATION,{suspect:$("accusation-suspect").value,weapon:$("accusation-weapon").value,room:$("accusation-room").value})){pendingGameAction="accusation";closeDialog("accusation-dialog");gameMessage("Waiting for accusation result…");renderGame();}};
$("reveal-card").onclick=()=>{if(selectedDisprove!==null&&!pendingGameAction&&send(MSG.DISPROVE_RESPONSE,{card:selectedDisprove})){pendingGameAction="disprove";message($("disprove-message"),"Waiting for confirmation…");renderGame();}};
$("disprove-dialog").addEventListener("cancel",e=>e.preventDefault());
$("end-turn").onclick=()=>{if(ownTurn()&&!pendingGameAction&&send(MSG.END_TURN)){pendingGameAction="end";gameMessage("Ending turn…");renderGame();}};
$("result-button").onclick=()=>{if(resultMode==="incorrect"){showScreen("game-screen");renderGame();}else{const detail=$("result-details");detail.hidden=false;detail.textContent=resultCase?"Secret case file: "+(Array.isArray(resultCase)?resultCase.map(displayCard).join(" · "):typeof resultCase==="object"?Object.values(resultCase).map(displayCard).join(" · "):String(resultCase)):"The server has not supplied the case file.";}};
renderSelection();renderLobby();
