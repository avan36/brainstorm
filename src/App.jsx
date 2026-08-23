import { useEffect, useRef, useState } from 'react';
import Setup from './components/Setup';
import Stage from './components/Stage';
import { dealScenes } from './components/StageDecor';
import { IdeaBoard, Transcript } from './components/Panels';
import Verdict from './components/Verdict';
import { streamMeeting, replyAs, stopMeeting } from './api';
import { decorateAgents, resetOddments } from './data';
import { randomTopic } from './topics';

const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const id = () => crypto.randomUUID();

// Playback pacing per event kind (ms). The backend returns the whole meeting
// at once; the theater is entirely client-side.
const DELAYS = {
  spoke: 1400, proposed: 1300, amended: 1100, upvoted: 550, invited: 750, joined: 1500,
  returned: 1400, vote_called: 950, vote_passed: 1100, vote_failed: 950,
  done: 500, kicked: 900, room_closed: 850, session_closed: 900,
};

// A room change is a walk at both ends, not a teleport: the mover crosses the
// room on foot and leaves by the door that goes where they are going, then
// walks in from the far side of that door to the spot they take — which, coming
// back to the plenary, is the spot they left, since a room's cast keeps its
// order. Both doors stay lit for the whole trip, so you see them shut as they
// arrive. WALK_MS is one leg of that, and is also hardcoded in `.walker`.
const WALK_MS = 700;

// How far the network is allowed to run ahead of the stage before the reader
// waits. Playing back live means what you are watching stays roughly where the
// panel actually is, instead of the stage lagging minutes behind a fast stream.
const QUEUE_DEPTH = 6;

const STILL = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// How long a slipped note stays in flight before it is cleared. Comfortably
// longer than the 750ms `invited` beat, so the throw finishes even if the next
// event has already landed.
const NOTE_FLIGHT = 1100;

const roomLabel = room => room === 'plenary' ? 'PLENARY' : room.replace('room-', 'ROOM ').toUpperCase();

export default function App() {
  const [topic, setTopic] = useState(() => randomTopic());
  const [panellists, setPanellists] = useState(4);
  const [mode, setMode] = useState('grounded');
  const [depth, setDepth] = useState('deep');
  // The uploaded PDF the panel reviews, as /api/brief returned it, or null.
  // Kept here rather than in Setup because it has to survive into the run and
  // ride along with every later call — refinement rounds and interjections
  // included, or the panel forgets what it was reading halfway through.
  const [brief, setBrief] = useState(null);
  const [crew, setCrew] = useState([]);
  const [phase, setPhase] = useState('setup'); // setup | casting | running
  const [entries, setEntries] = useState([]);
  const [ideas, setIdeas] = useState([]);
  // Speaker and bubble are per room, not per stage: rooms run at the same time,
  // so two people can be mid-sentence in different rooms and both must show.
  const [speakers, setSpeakers] = useState({});
  const [bubbles, setBubbles] = useState({});
  // Panellists currently walking from one room to another.
  const [moves, setMoves] = useState([]);
  // A note in flight between two panellists: set when someone slips an
  // invitation, measured once by the stage, then cleared on a timer.
  const [note, setNote] = useState(null);
  const [stageFull, setStageFull] = useState(false);
  // Where the three breakout rooms are this time round.
  const [scenes, setScenes] = useState(dealScenes);
  const [winner, setWinner] = useState(null);
  // The decision trail: the handful of events that actually moved the outcome,
  // kept apart from the chat log so the verdict modal reads as a summary.
  const [milestones, setMilestones] = useState([]);
  const [verdictOpen, setVerdictOpen] = useState(false);
  const [closed, setClosed] = useState(false);
  // Stopped for good: the panel is halted server-side and nothing here will
  // spend another credit. Distinct from paused, which only freezes playback.
  const [stopped, setStopped] = useState(false);
  const [message, setMessage] = useState('');
  // null = the whole meeting; a room id = read that room on its own. Rooms are
  // genuinely independent server-side, so this is the only way to read one the
  // way its occupants heard it.
  const [focusRoom, setFocusRoom] = useState(null);
  const [mentionIndex, setMentionIndex] = useState(0);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);
  const [connectionStatus, setConnectionStatus] = useState('offline');
  const [chatWidth, setChatWidth] = useState(300);
  const [chatExpanded, setChatExpanded] = useState(false);
  const workspace = useRef(null);
  const session = useRef(null);
  const cancelled = useRef(false);
  const request = useRef(null);
  const streamId = useRef(null);
  const noteTimer = useRef(null);
  const moveTimers = useRef([]);
  // One playback queue per room, each drained by its own loop — see enqueue().
  const queues = useRef({});
  const pumps = useRef({});
  // Bumped on every run so a loop left over from the last one stops for good.
  const run = useRef(0);
  // agent id → the room they are in *as far as playback is concerned*, updated
  // the moment they set off rather than when they arrive, so the duplicate
  // `joined` event every other mover in the batch carries doesn't restart the walk.
  const rooms = useRef({});
  // pid → title, so the decision trail can name proposals the way people do
  // rather than echoing "p3" at the reader.
  const titles = useRef({});
  const titleOf = pid => titles.current[pid] ? `“${titles.current[pid]}”` : pid;
  // `at` is what lets the chat tell a line that just arrived from the backlog
  // you scrolled into — see FRESH_MS in Panels.jsx.
  const addEntry = entry => setEntries(current => [...current, { id: id(), at: performance.now(), ...entry }]);
  const addStep = step => setMilestones(current => [...current, { id: id(), ...step }]);

  async function start(refinement = '', existingCast = null) {
    const cleanTopic = topic.trim() || 'a delightful new community space';
    setTopic(cleanTopic); setPhase('running'); setError('');
    setWinner(null); setIdeas([]); setEntries([]); setCrew([]); setSpeakers({}); setBubbles({});
    setMilestones([]); setVerdictOpen(false); setClosed(false); setStopped(false);
    setMessage(''); setConnectionStatus('offline'); setFocusRoom(null);
    window.clearTimeout(noteTimer.current); setNote(null);
    clearMoves();
    resetOddments();
    setScenes(dealScenes());
    queues.current = {}; pumps.current = {};
    const token = ++run.current;
    cancelled.current = false;
    rooms.current = {};
    streamId.current = null;
    titles.current = {};
    request.current?.abort();
    request.current = new AbortController();
    const byName = {};
    session.current = { agents: [] };
    addEntry({ type: 'system', text: '🎭 The stage is open. Panellists will appear as they are created.' });

    let data;
    try {
      const meetingTopic = refinement ? `${cleanTopic}\n\n${refinement}` : cleanTopic;
      data = await streamMeeting(meetingTopic, { panellists, mode, depth, cast: existingCast, brief }, {
        meta: update => {
          streamId.current = update.id;
          setConnectionStatus(update.engine === 'llm' ? 'online' : 'offline');
        },
        agent: update => {
          const agent = decorateAgents([update.agent])[0];
          byName[agent.name] = agent;
          rooms.current[agent.id] = agent.room;
          session.current.agents.push(update.agent);
          setCrew(current => [...current, agent]);
          addEntry({ type: 'system', text: `✦ ${agent.name} joins the panel — ${agent.role}.` });
        },
        event: async update => {
          if (cancelled.current) return;
          enqueue(update.event, byName, token);
          while (!cancelled.current && token === run.current && queued() > QUEUE_DEPTH) await wait(120);
        },
      }, request.current.signal);
    } catch (exception) {
      if (exception.name === 'AbortError') return;
      if (!cancelled.current) { setError(exception.message); setPhase('setup'); }
      return;
    }
    if (cancelled.current) return;
    // The stream is done; the rooms on stage may still have lines to play out.
    await Promise.all(Object.values(pumps.current));
    if (cancelled.current) return;

    session.current = data;
  }

  const queued = () => Object.values(queues.current).reduce((total, room) => total + room.length, 0);

  // Rooms genuinely run at the same time — the orchestrator gives each one a
  // turn per round — so they play back at the same time too: one loop per room,
  // each pacing itself. A single queue made room-b wait out room-a's beat even
  // though neither room could hear the other.
  function enqueue(event, byName, token) {
    (queues.current[event.room] ||= []).push(event);
    pumps.current[event.room] ||= pump(event.room, byName, token);
  }

  async function pump(room, byName, token) {
    while (queues.current[room]?.length && !cancelled.current && token === run.current) {
      const event = queues.current[room].shift();
      // A turn whose only move is a vote still comes with a line — "that one
      // holds up, P3 gets my vote" — which the ▲ entry already says. Drop it
      // so the chat carries argument and the vote reads as bookkeeping.
      const next = queues.current[room][0];
      if (event.kind === 'spoke' && next?.kind === 'upvoted' && next.agent === event.agent) continue;
      applyEvent(event, byName);
      await wait(DELAYS[event.kind] ?? 500);
    }
    delete pumps.current[room];
  }

  // Walk `movers` across the stage and into `room`, `from` saying which room
  // each of them set off from. They only join the new room's cast when they are
  // through the door; until then their old seat is held empty, and from there
  // they still have the walk from the door to their spot to make.
  function walkTo(movers, room, from) {
    const moving = new Set(movers.map(agent => agent.id));
    const arrive = () => setCrew(current => current.map(agent => moving.has(agent.id) ? { ...agent, room } : agent));
    if (STILL) { arrive(); return; }
    const move = { id: id(), room, from, agents: movers };
    setMoves(current => [...current, move]);
    moveTimers.current.push(
      // Joining the cast and setting off from the door are one state change, so
      // the second leg is measured against the seat they are about to stand in
      // rather than the layout they interrupted.
      window.setTimeout(() => {
        arrive();
        setMoves(current => current.map(other => other.id === move.id ? { ...other, arriving: true } : other));
      }, WALK_MS),
      window.setTimeout(() => setMoves(current => current.filter(other => other.id !== move.id)), WALK_MS * 2),
    );
  }

  function clearMoves() {
    moveTimers.current.forEach(window.clearTimeout);
    moveTimers.current = [];
    setMoves([]);
  }

  function refine(feedback) {
    const proposalContext = ideas.map(idea =>
      `- ${idea.pid} "${idea.title}" by ${idea.author}: ${idea.text}`,
    ).join('\n');
    const refinement = [
      'This is a follow-up round. Return to the drawing board and reconsider the original topic.',
      'The previous round produced these proposals:',
      proposalContext || '(No proposals were carried forward.)',
      `The user added: ${feedback}`,
      'Develop, challenge, combine, or replace these ideas, then reach a new decision.',
    ].join('\n');
    const existingCast = session.current?.agents?.map(agent => agent.persona) || null;
    setVerdictOpen(false);
    start(refinement, existingCast);
  }

  function applyEvent(event, byName) {
    const agent = byName[event.agent];
    const room = roomLabel(event.room);
    // Both forms: the label is what the reader sees, the id is what the room
    // filter matches on, so an entry can never drift from the room it happened in.
    const at = { room, roomId: event.room };
    const data = event.data || {};
    switch (event.kind) {
      case 'spoke':
        setSpeakers(current => ({ ...current, [event.room]: agent?.id ?? null }));
        setBubbles(current => ({ ...current, [event.room]: agent ? { agent: agent.id, text: data.text, type: 'speech' } : null }));
        addEntry({ who: event.agent, text: data.text, ...at, color: agent?.color });
        break;
      case 'proposed':
        titles.current[data.proposal_id] = data.title;
        if (data.carried_from) {
          setIdeas(current => current.map(idea => idea.pid === data.proposal_id ? { ...idea, room, carried: true } : idea));
          addEntry({ type: 'system', text: `📌 ${event.agent} carries “${data.title}” back to the plenary.`, ...at });
          addStep({ kind: 'carried', mark: '📌', text: `${event.agent} carries “${data.title}” back to the plenary.` });
        } else {
          setIdeas(current => [...current, { id: id(), pid: data.proposal_id, title: data.title, text: data.body, author: event.agent, room, votes: 0, voters: [], color: agent?.color }]);
          addEntry({ type: 'action', text: `📝 ${event.agent} pins ${data.proposal_id}: “${data.title}”`, ...at });
          addStep({ kind: 'proposal', mark: '📝', text: `${event.agent} proposes “${data.title}”.`, room });
        }
        break;
      case 'amended':
        // The board shows one live version of an idea, not its drafts: the
        // author rewrote it to buy somebody's backing, and that is the one
        // being voted on.
        setIdeas(current => current.map(idea => idea.pid === data.proposal_id ? { ...idea, text: data.body } : idea));
        addEntry({ type: 'action', text: `✏️ ${event.agent} rewrites ${data.proposal_id}: “${data.title}”`, ...at });
        break;
      case 'upvoted':
        setBubbles(current => ({ ...current, [event.room]: agent ? { agent: agent.id, text: `▲ ${data.proposal_id}`, type: 'vote' } : null }));
        setIdeas(current => current.map(idea => idea.pid === data.proposal_id
          ? { ...idea, votes: idea.votes + 1, voters: [...(idea.voters || []), event.agent] }
          : idea));
        addEntry({ type: 'action', text: `▲ ${event.agent} upvotes ${data.proposal_id}`, ...at });
        break;
      case 'joined':
      case 'returned': {
        // Everyone in a batch gets their own copy of the event carrying the
        // same group, so only move the people who aren't there (or on their way).
        const movers = (data.group || [event.agent])
          .map(name => byName[name])
          .filter(mover => mover && rooms.current[mover.id] !== event.room);
        if (movers.length) {
          // Where each of them is walking from, read before it is overwritten:
          // it decides which door of the new room they come in by.
          const from = Object.fromEntries(movers.map(mover => [mover.id, rooms.current[mover.id]]));
          for (const mover of movers) rooms.current[mover.id] = event.room;
          walkTo(movers, event.room, from);
        }
        addEntry({ type: 'action', text: `🚪 ${event.agent} ${event.kind === 'joined' ? 'heads to' : 'returns to'} ${room}`, ...at });
        if (event.kind === 'joined' && event.room !== 'plenary') {
          const group = data.group || [event.agent];
          // Every mover in a batch gets its own event carrying the same group;
          // only the first one should write a step.
          if (group[0] === event.agent) {
            addStep({ kind: 'split', mark: '🚪', text: `${group.join(' and ')} break away to ${room}.` });
          }
        }
        break;
      }
      case 'invited': {
        addEntry({ type: 'action', text: `✉️ ${event.agent} slips an invitation to ${data.target} — “meet me in ${roomLabel(data.room)}”`, ...at });
        // Only animate when both ends are on stage; a note from or to somebody
        // we can't place would have to fly in from nowhere.
        const target = byName[data.target];
        if (agent && target) {
          window.clearTimeout(noteTimer.current);
          setNote({ id: id(), from: agent.id, to: target.id });
          noteTimer.current = window.setTimeout(() => setNote(null), NOTE_FLIGHT);
        }
        break;
      }
      case 'vote_called':
        addEntry({ type: 'system', text: `🗳 ${event.agent} calls a vote on ${data.proposal_id} in ${room}.`, ...at });
        addStep({ kind: 'vote', mark: '🗳', text: `${event.agent} calls a vote on ${titleOf(data.proposal_id)}.`, room });
        break;
      case 'vote_passed':
        addEntry({ type: 'system', text: `✅ Vote passes ${data.yes}/${data.of} in ${room}.`, ...at });
        addStep({ kind: 'passed', mark: '✅', text: `Carried ${data.yes}–${data.of - data.yes}: ${titleOf(data.proposal_id)}.`, room });
        break;
      case 'vote_failed':
        addEntry({ type: 'system', text: `❌ Vote fails ${data.yes}/${data.of} in ${room}.`, ...at });
        addStep({ kind: 'failed', mark: '❌', text: `Falls ${data.yes}–${data.of - data.yes}: ${titleOf(data.proposal_id)}.`, room });
        break;
      case 'done':
        addEntry({ type: 'action', text: `🤐 ${event.agent} has nothing further`, ...at });
        break;
      case 'kicked':
        addEntry({ type: 'system', text: `💥 ${event.agent} is voted out of ${room}.`, ...at });
        addStep({ kind: 'kicked', mark: '💥', text: `${event.agent} is voted out of ${room}.` });
        break;
      case 'room_closed':
        addEntry({ type: 'system', text: `🔒 ${room} wraps up.`, ...at });
        break;
      case 'session_closed':
        if (data.answer) setWinner(data.answer);
        addEntry({ type: 'system', text: data.answer ? `🏛 The session closes — ${data.answer} is the panel's answer.` : '🏛 The session closes without an agreed answer.', ...at });
        addStep({ kind: 'closed', mark: '🏛', text: data.answer ? 'The plenary closes and the answer stands.' : 'The plenary closes with nothing carried.' });
        setSpeakers({});
        setBubbles({});
        setClosed(true);
        setVerdictOpen(true);
        break;
      default:
        break;
    }
  }

  // The whole run as plain text, for pasting into another model to judge the
  // output. Entries are already in order, so this is just a re-render of them
  // plus the context the transcript itself never spells out.
  function transcriptText(visibleEntries) {
    const lines = [
      `TOPIC: ${topic}`,
      // Without this a pasted log reads as a panel citing a document that
      // isn't in it — half the argument is about pages the reader can't see.
      ...(brief ? [`BRIEF: ${brief.filename} (${brief.pages} page(s) read${brief.truncated ? ', trimmed' : ''})`] : []),
      `MODE: ${mode} · ${crew.length} panellists · ${connectionStatus}`,
      focusRoom ? `ROOM: ${roomLabel(focusRoom)} only` : 'ROOM: all rooms',
      '',
      'PANEL',
      // Where each panellist is standing, not just who they are: half the run is
      // people walking into side rooms, and a pasted log with no rooms in it
      // reads as one conversation that keeps changing subject.
      ...(crew.length ? crew.map(agent => `- ${agent.name} — ${agent.role} [${agent.cognition}] · in ${roomLabel(agent.room)}`) : ['(none yet)']),
      '',
      'ACTIVITY',
      ...visibleEntries.map(entry => {
        const room = entry.room ? `[${entry.room}] ` : '';
        return entry.who ? `${room}${entry.who}: ${entry.text}` : `${room}${entry.text}`;
      }),
    ];
    // Reading one room means reading its board too — a proposal pinned in
    // room-b was never visible to anyone in room-a.
    const shown = focusRoom ? ideas.filter(idea => idea.room === roomLabel(focusRoom)) : ideas;
    if (shown.length) {
      lines.push('', 'PROPOSALS');
      for (const idea of shown) {
        // The board shows where a proposal was pinned and whether it was carried
        // back; those are the two facts that say whether the whole room saw it.
        const where = idea.carried ? `${idea.room} · carried` : idea.room;
        lines.push(`- ${idea.pid} “${idea.title}” — ${idea.author} · ${where} · ▲${idea.votes}${winner === idea.pid ? ' · WINNER' : ''}`);
        lines.push(`  ${idea.text}`);
      }
    }
    return lines.join('\n');
  }

  async function copyTranscript(visible) {
    const text = transcriptText(visible);
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // Clipboard API is unavailable outside secure contexts; fall back to the
      // old execCommand trick rather than silently doing nothing.
      const field = document.createElement('textarea');
      field.value = text;
      field.style.position = 'fixed';
      field.style.opacity = '0';
      document.body.appendChild(field);
      field.select();
      document.execCommand('copy');
      field.remove();
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  async function interject(event) {
    event.preventDefault();
    const text = message.trim();
    if (!text || !session.current) return;
    const mentioned = crew.find(agent => text.toLowerCase().includes(`@${agent.name.split(' ')[0].toLowerCase()}`));
    const responder = mentioned || crew[Math.floor(Math.random() * crew.length)];
    // The exchange belongs to whichever room the responder is standing in, so
    // it shows up when you read that room alone.
    const at = { room: roomLabel(responder.room), roomId: responder.room };
    addEntry({ who: 'You', text, type: 'user', ...at });
    setMessage('');
    setSpeakers(current => ({ ...current, [responder.room]: responder.id }));
    setBubbles(current => ({ ...current, [responder.room]: { agent: responder.id, text: '…', type: 'speech' } }));
    try {
      const { text: answer } = await replyAs(topic, responder.persona, text.replace(/^@\w+\s*/, ''), brief);
      setBubbles(current => ({ ...current, [responder.room]: { agent: responder.id, text: answer, type: 'speech' } }));
      addEntry({ who: responder.name, text: answer, ...at, color: responder.color });
    } catch (exception) {
      addEntry({ type: 'system', text: `⚠️ ${responder.name} couldn't answer: ${exception.message}`, ...at });
    } finally {
      setSpeakers(current => ({ ...current, [responder.room]: null }));
    }
  }

  useEffect(() => {
    if (!stageFull) return undefined;
    const escape = event => { if (event.key === 'Escape') setStageFull(false); };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [stageFull]);

  // Casting notices have no room; they belong to the meeting, not to a room.
  const visibleEntries = focusRoom ? entries.filter(entry => entry.roomId === focusRoom) : entries;

  const mentionMatch = message.match(/(^|\s)@([^\s@]*)$/);
  const mentionQuery = mentionMatch?.[2].toLowerCase() ?? '';
  const mentionOptions = mentionMatch
    ? crew.filter(agent => `${agent.name} ${agent.role}`.toLowerCase().includes(mentionQuery))
    : [];

  function chooseMention(agent) {
    const firstName = agent.name.split(' ')[0];
    setMessage(current => current.replace(/(^|\s)@([^\s@]*)$/, `$1@${firstName} `));
    setMentionIndex(0);
  }

  function handleMessageKeyDown(event) {
    if (!mentionOptions.length) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const direction = event.key === 'ArrowDown' ? 1 : -1;
      setMentionIndex(current => (current + direction + mentionOptions.length) % mentionOptions.length);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      chooseMention(mentionOptions[mentionIndex] || mentionOptions[0]);
    }
  }

  function resizeChat(event) {
    if (chatExpanded || !workspace.current) return;
    event.preventDefault();
    const bounds = workspace.current.getBoundingClientRect();
    const update = pointerEvent => {
      const width = Math.min(bounds.width * .65, Math.max(240, bounds.right - pointerEvent.clientX));
      setChatWidth(Math.round(width));
    };
    const finish = () => {
      window.removeEventListener('pointermove', update);
      window.removeEventListener('pointerup', finish);
    };
    window.addEventListener('pointermove', update);
    window.addEventListener('pointerup', finish, { once: true });
  }

  function resizeChatWithKeyboard(event) {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    const direction = event.key === 'ArrowLeft' ? 1 : -1;
    const maximum = workspace.current ? workspace.current.getBoundingClientRect().width * .65 : 640;
    setChatWidth(current => Math.min(maximum, Math.max(240, current + direction * 24)));
  }

  // The hard stop: tell the backend to abandon the meeting, hang up, and put the
  // room in a state where nothing left on screen can start another model call.
  function stop() {
    if (stopped) return;
    setStopped(true);
    setConnectionStatus('offline');
    cancelled.current = true;
    run.current += 1;
    if (streamId.current) stopMeeting(streamId.current).catch(() => {});
    request.current?.abort();
    setSpeakers({}); setBubbles({}); setNote(null); clearMoves();
    addEntry({ type: 'system', text: '⏹ Session stopped. The panel is done and no further AI calls will be made.' });
  }

  function leave() {
    cancelled.current = true; run.current += 1; request.current?.abort(); session.current = null;
    // Walking away has to stop the spend too, not just the playback.
    if (streamId.current) stopMeeting(streamId.current).catch(() => {});
    streamId.current = null;
    window.clearTimeout(noteTimer.current); setNote(null); setStageFull(false); clearMoves();
    // The brief goes with it: this hands back a blank setup screen with a fresh
    // suggested topic, and a document left attached to that belongs to nothing.
    setTopic(current => randomTopic(current)); setBrief(null);
    setPhase('setup'); setSpeakers({}); setBubbles({});
  }

  return <>
    <div className="app-shell">
      <header>
        <div className="logo">BRAINSTORM STAGE<span>_</span></div>
        <p>One stage, many ways of thinking.</p>
      </header>
      {phase === 'setup' && <Setup {...{ topic, setTopic, panellists, setPanellists, mode, setMode, depth, setDepth, brief, setBrief, start, error }} />}
      {phase === 'running' && <main className="session">
        <div className="topic-chip"><small>TOPIC</small>{topic}{brief && <span className="brief-tag" title={`${brief.filename} — the panel is reviewing this`}>📄 {brief.filename}</span>}<span className={`api-state ${connectionStatus === 'online' && !stopped ? 'connected' : ''}`}>{stopped ? 'offline' : connectionStatus}</span></div>
        <div ref={workspace} className={`workspace ${chatExpanded ? 'chat-expanded' : ''} ${stageFull ? 'fullscreen' : ''}`} style={{ '--chat-width': `${chatWidth}px` }}>
          <Stage crew={crew} speakers={speakers} bubbles={bubbles} moves={moves} scenes={scenes} focusRoom={focusRoom} onFocusRoom={setFocusRoom} note={note} fullscreen={stageFull} onToggleFullscreen={() => { setChatExpanded(false); setStageFull(current => !current); }} />
          <div className="chat-resizer" role="separator" aria-label="Resize chat" aria-orientation="vertical" tabIndex="0" onPointerDown={resizeChat} onKeyDown={resizeChatWithKeyboard} />
          <Transcript entries={visibleEntries} onCopy={() => copyTranscript(visibleEntries)} copied={copied} focusRoom={focusRoom} focusLabel={focusRoom && roomLabel(focusRoom)} onClearFocus={() => setFocusRoom(null)} expanded={chatExpanded} onToggleExpanded={() => setChatExpanded(current => !current)} />
        </div>
        <IdeaBoard ideas={ideas} winner={winner} />
      </main>}
    </div>
    {verdictOpen && <Verdict
      winner={ideas.find(idea => idea.pid === winner) || null}
      milestones={milestones}
      ideas={ideas}
      topic={topic}
      onRefine={refine}
      onClose={() => setVerdictOpen(false)}
    />}
    {phase === 'running' && <footer className="dock"><div className="dock-inner">
      <div className="controls">
        {closed
          ? <button className="button" onClick={() => setVerdictOpen(true)}>🏛 The verdict</button>
          : null}
        {!stopped && !closed && <button className="button danger" onClick={stop} title="End the conversation now — no further AI calls">⏹ Stop</button>}
        <button className="button secondary" onClick={leave}>✕ New session</button>
      </div>
      {!stopped && <form onSubmit={interject}><div className="message-field">
        {mentionOptions.length > 0 && <div className="mention-menu" role="listbox" aria-label="Agents">
          {mentionOptions.map((agent, index) => <button
            type="button"
            role="option"
            aria-selected={index === mentionIndex}
            className={index === mentionIndex ? 'selected' : ''}
            key={agent.id}
            onMouseDown={event => event.preventDefault()}
            onClick={() => chooseMention(agent)}
          ><span style={{ '--agent': agent.color }}>@{agent.name.split(' ')[0]}</span><small>{agent.name} · {agent.role}</small></button>)}
        </div>}
        <input value={message} onChange={event => { setMessage(event.target.value); setMentionIndex(0); }} onKeyDown={handleMessageKeyDown} placeholder="Jump in… @mention any agent" aria-label="Message the group" aria-autocomplete="list" aria-expanded={mentionOptions.length > 0} />
      </div><button className="button">Say it</button></form>}
    </div></footer>}
  </>;
}
