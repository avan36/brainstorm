const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

async function post(path, body, signal) {
  let response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal,
    });
  } catch (exception) {
    // Browsers report a refused connection as a bare "Load failed" / "Failed to
    // fetch", which tells you nothing. Almost always the backend just isn't up.
    if (exception.name === 'AbortError') throw exception;
    throw new Error(
      `Can't reach the API at ${API_URL}. Start it with: uvicorn main:app --reload --port 8000`,
    );
  }
  if (!response.ok) {
    const detail = await response.json().then(b => b.detail).catch(() => null);
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return response.json();
}

// Reads a PDF into the brief the panel argues over. Nothing is stored server
// side: the extracted text comes straight back and rides along with each
// request below, the same way the cast does.
export async function uploadBrief(file, signal) {
  const form = new FormData();
  form.append('file', file);
  let response;
  try {
    // No Content-Type header on purpose — the browser has to set the multipart
    // boundary itself, and naming the type here breaks the upload.
    response = await fetch(`${API_URL}/api/brief`, { method: 'POST', body: form, signal });
  } catch (exception) {
    if (exception.name === 'AbortError') throw exception;
    throw new Error(`Can't reach the API at ${API_URL}. Start it with: uvicorn main:app --reload --port 8000`);
  }
  if (!response.ok) {
    const detail = await response.json().then(body => body.detail).catch(() => null);
    throw new Error(detail || `Couldn't read that PDF (${response.status})`);
  }
  return response.json();
}

// Runs a whole orchestrated meeting server-side and returns its event log for
// playback. That's many sequential Claude calls, so expect it to take a while;
// without a key configured the backend errors rather than faking it.
// depth: 'fast' (small model, short budget) or 'deep' (large model, longer budget).
export function runMeeting(topic, { panellists, mode, depth, brief }, signal) {
  return post('/api/meeting', { topic, panellists, mode, depth, brief }, signal);
}

// depth: 'fast' (small model, short budget) or 'deep' (large model, longer budget).
export async function streamMeeting(topic, { panellists, mode, depth, cast, brief }, handlers = {}, signal) {
  let response;
  try {
    response = await fetch(`${API_URL}/api/meeting/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic, panellists, mode, depth, cast, brief }),
      signal,
    });
  } catch (exception) {
    if (exception.name === 'AbortError') throw exception;
    throw new Error(`Can't reach the API at ${API_URL}. Start it with: uvicorn main:app --reload --port 8000`);
  }
  if (!response.ok) {
    const detail = await response.json().then(body => body.detail).catch(() => null);
    throw new Error(detail || `Request failed (${response.status})`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let result;
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';
    for (const line of lines) {
      if (!line.trim()) continue;
      const update = JSON.parse(line);
      if (update.type === 'error') throw new Error(update.message);
      if (update.type === 'result') result = update;
      const handler = handlers[update.type];
      if (handler) await handler(update);
    }
    if (done) break;
  }
  return result;
}

// Tells the backend to abandon a running meeting. Aborting the fetch only stops
// the playback — the panel keeps calling Mistral server-side until this lands.
export function stopMeeting(id) {
  return post('/api/meeting/stop', { id });
}

// Casts the panel, gets everyone's opening pitch, and runs the deliberation.
// That's a dozen sequential Mistral calls, so expect this to take a while.
export function startSession(topic, { panellists, mode }, signal) {
  return post('/api/session', { topic, panellists, mode }, signal);
}

export function replyAs(topic, persona, message, brief, signal) {
  return post('/api/reply', { topic, persona, message, brief }, signal);
}

// Adds one more voice to a panel that's already on stage. The existing cast and
// their pitches go along so the newcomer differs from everyone in the room.
export function addPanellist(topic, { mode, cast, pitches }, signal) {
  return post('/api/panellist', { topic, mode, cast, pitches }, signal);
}
