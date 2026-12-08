const palette = {
  Manya: ['#e4baab', '#352625'], Umesh: ['#bfcd9c', '#293325'],
  Prabhat: ['#b6cce5', '#263345'], Prakriti: ['#d5b9db', '#36283e'],
  Advit: ['#e3cf9e', '#3d3426']
};
const steps = [
  ['input', '01', 'Input + safety', '⌁'],
  ['emotion', '02', 'Emotion', '◈'],
  ['memory', '03', 'Memory', '✳'],
  ['context', '04', 'RAG + prompt', '◎'],
  ['ollama', '05', 'Ollama', '✦'],
  ['save', '06', 'Save', '✓']
];
const state = { characters: [], chats: [], current: null, view: 'conversation', busy: false };
const el = id => document.getElementById(id);

async function api(path, options) {
  let response;
  try { response = await fetch('/api' + path, options); }
  catch { throw new Error('Cannot reach the Voka server.'); }
  if (!response.ok) {
    let body = {};
    try { body = await response.json(); } catch { /* non-JSON response */ }
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status})`);
  }
  return response.json();
}
function alertUser(message) {
  el('notice').textContent = message;
  el('notice').hidden = !message;
}
function avatar(name, className = 'avatar') {
  const node = document.createElement('span');
  node.className = className;
  node.textContent = name[0];
  const [fg, bg] = palette[name] || ['#c5ed87', '#293d30'];
  node.style.color = fg; node.style.background = bg;
  return node;
}
function empty(node) { node.replaceChildren(); }

function renderContacts() {
  const list = el('contacts'), cards = el('welcome-contacts');
  empty(list); empty(cards);
  for (const person of state.characters) {
    const contact = document.createElement('button');
    contact.className = 'contact' + (state.current?.character === person.name ? ' selected' : '');
    contact.append(avatar(person.name));
    const labels = document.createElement('span');
    const title = document.createElement('strong'); title.textContent = person.name;
    const role = document.createElement('small'); role.textContent = person.personality.split(',')[0];
    labels.append(title, role);
    const plus = document.createElement('span'); plus.className = 'plus'; plus.textContent = '↗';
    contact.append(labels, plus);
    contact.title = `Start a new chat with ${person.name}`;
    contact.onclick = () => createChat(person.name);
    list.append(contact);

    const card = document.createElement('button'); card.className = 'welcome-card';
    card.append(avatar(person.name));
    const name = document.createElement('strong'); name.textContent = person.name;
    const caption = document.createElement('small'); caption.textContent = person.personality.split(',')[0];
    const arrow = document.createElement('span'); arrow.className = 'arrow'; arrow.textContent = '↗';
    card.append(name, arrow, caption);
    card.onclick = () => createChat(person.name);
    cards.append(card);
  }
}
function renderChats() {
  const list = el('chats'); empty(list);
  if (!state.chats.length) {
    const emptyText = document.createElement('div'); emptyText.className = 'empty-sidebar';
    emptyText.textContent = 'No conversations yet. Select a companion to begin.';
    list.append(emptyText);
  }
  for (const chat of state.chats) {
    const button = document.createElement('button');
    button.className = 'chat-item' + (state.current?.id === chat.id ? ' selected' : '');
    const icon = document.createElement('span'); icon.className = 'chat-icon'; icon.textContent = '◌';
    const label = document.createElement('span');
    const title = document.createElement('strong'); title.textContent = chat.character;
    const preview = document.createElement('small');
    preview.textContent = chat.preview || new Date(chat.started_at).toLocaleDateString();
    label.append(title, preview); button.append(icon, label);
    button.onclick = () => openChat(chat.id);
    list.append(button);
  }
}
async function refreshChats() { state.chats = await api('/chats'); renderChats(); }
async function createChat(character) {
  if (state.busy) return;
  alertUser('');
  try {
    const chat = await api('/chats', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ character }) });
    await refreshChats(); await openChat(chat.id);
  } catch (err) { alertUser(err.message); }
}
async function openChat(id) {
  if (state.busy) return;
  alertUser('');
  try {
    state.current = await api('/chats/' + id);
    el('welcome').hidden = true; el('workspace').hidden = false;
    el('breadcrumb-name').textContent = state.current.character.toUpperCase();
    el('hero-name').textContent = state.current.character;
    const person = state.characters.find(p => p.name === state.current.character);
    el('hero-description').textContent = person?.personality || 'Your companion';
    const hero = el('hero-avatar'); hero.replaceWith(avatar(state.current.character, 'hero-avatar'));
    document.querySelector('.hero-avatar').id = 'hero-avatar';
    renderMessages(); renderContacts(); renderChats(); resetFlow();
    if (state.view === 'memory') await renderMemory();
    showView(state.view);
    el('menu-toggle').closest('.shell').querySelector('.sidebar').classList.remove('open');
  } catch (err) { alertUser(err.message); }
}
function renderMessages() {
  const list = el('messages'); empty(list);
  if (!state.current?.messages?.length) {
    const placeholder = document.createElement('div'); placeholder.className = 'empty-chat';
    const icon = document.createElement('span'); icon.className = 'empty-glyph'; icon.textContent = '✳';
    placeholder.append(icon, document.createTextNode(`A fresh conversation with ${state.current.character}. Say hello when you're ready.`));
    list.append(placeholder);
  } else {
    for (const item of state.current.messages) {
      const row = document.createElement('div'); row.className = 'message ' + item.role;
      const symbol = document.createElement('span'); symbol.className = 'small-avatar';
      symbol.textContent = item.role === 'user' ? 'Y' : state.current.character[0];
      const bubble = document.createElement('span'); bubble.className = 'bubble'; bubble.textContent = item.content;
      row.append(symbol, bubble); list.append(row);
    }
  }
  list.scrollTop = list.scrollHeight;
}
function showView(name) {
  state.view = name;
  for (const view of ['conversation', 'memory', 'flow']) el(view + '-view').hidden = view !== name;
  document.querySelectorAll('.tab').forEach(tab => tab.classList.toggle('active', tab.dataset.view === name));
  if (name === 'memory') renderMemory().catch(err => alertUser(err.message));
}
function resetFlow() {
  const diagram = el('flow-diagram'); empty(diagram);
  for (const [key, number, title, icon] of steps) {
    const node = document.createElement('div'); node.className = 'flow-node'; node.dataset.step = key;
    const num = document.createElement('div'); num.className = 'node-number'; num.textContent = `STEP ${number}`;
    const glyph = document.createElement('div'); glyph.className = 'node-icon'; glyph.textContent = icon;
    const heading = document.createElement('strong'); heading.textContent = title;
    const description = document.createElement('small'); description.textContent = 'Waiting';
    node.append(num, glyph, heading, description); diagram.append(node);
  }
  el('flow-caption-text').textContent = 'Waiting for your next message';
}
function updateFlow(message) {
  const node = [...el('flow-diagram').children].find(item => item.dataset.step === message.step);
  if (!node) return;
  node.className = 'flow-node ' + message.status;
  node.querySelector('small').textContent = message.detail || message.status;
  if (message.status === 'active') el('flow-caption-text').textContent = node.querySelector('strong').textContent + ' · ' + message.detail;
  if (message.step === 'save' && message.status === 'done') el('flow-caption-text').textContent = 'Reply complete · your journey is saved';
}
async function renderMemory() {
  const graph = el('memory-graph'); empty(graph);
  const rows = await api('/memories');
  if (!rows.length) {
    const tip = document.createElement('div'); tip.className = 'graph-empty';
    tip.textContent = 'Your memory map is waiting to grow. Share a fact or preference with a companion, then come back here.';
    graph.append(tip); el('memory-legend').textContent = 'Memories are shared with the character they were saved under.';
    return;
  }
  const root = document.createElement('div'); root.className = 'graph-root'; root.textContent = '✳  You';
  graph.append(root);
  const columns = document.createElement('div'); columns.className = 'graph-columns';
  for (const person of state.characters) {
    const notes = rows.filter(row => row.character === person.name);
    if (!notes.length) continue;
    const col = document.createElement('div'); col.className = 'graph-column';
    const line = document.createElement('div'); line.className = 'graph-line';
    const node = document.createElement('div'); node.className = 'graph-person'; node.textContent = `${person.name} · ${notes.length}`;
    col.append(line, node);
    for (const note of notes) {
      const edge = document.createElement('div'); edge.className = 'graph-line';
      const item = document.createElement('div'); item.className = 'graph-memory';
      const type = document.createElement('small'); type.textContent = note.type.replaceAll('_', ' ');
      item.append(type, document.createTextNode(note.content)); col.append(edge, item);
    }
    columns.append(col);
  }
  graph.append(columns);
  el('memory-legend').textContent = `${rows.length} saved notes · displaying up to 150 recent memories`;
}
async function submitMessage(event) {
  event.preventDefault();
  if (state.busy || !state.current) return;
  const input = el('message-input'), text = input.value.trim();
  if (!text) return;
  state.busy = true; input.disabled = true; el('send-button').disabled = true;
  input.value = ''; alertUser(''); resetFlow(); showView('flow');
  // The backend emits each stage when it actually begins or finishes.
  try {
    const response = await fetch(`/api/chats/${state.current.id}/messages`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text })
    });
    if (!response.ok) {
      const body = await response.json();
      throw new Error(body.detail || `Request failed (${response.status})`);
    }
    const reader = response.body.getReader(), decoder = new TextDecoder();
    let buffer = '', finished = false;
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const packets = buffer.split('\n\n'); buffer = packets.pop();
      for (const packet of packets) {
        const line = packet.split('\n').find(part => part.startsWith('data: '));
        if (!line) continue;
        const item = JSON.parse(line.slice(6));
        if (item.type === 'stage') updateFlow(item);
        if (item.type === 'error') throw new Error(item.message);
        if (item.type === 'result') finished = true;
      }
      if (done) break;
    }
    if (!finished) throw new Error('The response ended before the conversation was complete.');
    state.current = await api('/chats/' + state.current.id);
    renderMessages(); await refreshChats();
    showView('conversation');
  } catch (err) {
    alertUser(err.message + ' Your message may have been saved; check the chat before resending.');
    try { state.current = await api('/chats/' + state.current.id); renderMessages(); } catch { /* server may be down */ }
    showView('conversation');
  } finally {
    state.busy = false; input.disabled = false; el('send-button').disabled = false; input.focus();
  }
}
async function boot() {
  el('top-date').textContent = new Date().toLocaleDateString(undefined, { month: 'short', day: 'numeric' }).toUpperCase();
  el('composer').addEventListener('submit', submitMessage);
  el('message-input').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); el('composer').requestSubmit(); }
  });
  document.querySelectorAll('.tab').forEach(tab => tab.onclick = () => showView(tab.dataset.view));
  el('new-chat').onclick = () => {
    if (state.current) createChat(state.current.character);
    else document.querySelector('.contact')?.focus();
  };
  el('new-with-contact').onclick = () => state.current && createChat(state.current.character);
  el('menu-toggle').onclick = () => document.querySelector('.sidebar').classList.toggle('open');
  resetFlow();
  try {
    state.characters = await api('/characters'); renderContacts();
    await refreshChats();
  } catch (err) { alertUser(err.message + ' Start PostgreSQL, then reload this page.'); }
}
boot();
