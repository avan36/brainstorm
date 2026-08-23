import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import Avatar from './Avatar';
import StageDecor, { Door, RoomDecor, SCENE_NAMES } from './StageDecor';
import { drawSprite } from '../sprites';

const ROOMS = [
  ['plenary', 'Plenary'],
  ['room-a', 'Room A'],
  ['room-b', 'Room B'],
  ['room-c', 'Room C'],
];

// Which doors each room has, and where each one leads. The plenary opens onto
// every breakout room; a breakout room has the one door back. A walk therefore
// always leaves by a door of the room it is leaving — you cannot reach a door
// in a room you have not walked to yet.
const DOORS = {
  plenary: ['room-a', 'room-b', 'room-c'],
  'room-a': ['plenary'],
  'room-b': ['plenary'],
  'room-c': ['plenary'],
};

// The door you leave `from` by, headed for `to`. Breakout to breakout is two
// hops in the fiction, so both ends use their door onto the plenary.
const exitDoor = (from, to) => (from === 'plenary' ? to : 'plenary');

// How long somebody has to be the only person in a room before they admit it.
// Room splits resolve in one round, so a shorter dwell just flashes the bubble
// at people who were briefly alone in passing.
const LONELY_AFTER = 2500;

// One panellist crossing the stage on foot. Two frames — `idle` has the legs
// together, `walk` has them apart — swapped fast enough to read as a stride.
function Walker({ walker }) {
  const canvas = useRef(null);

  useEffect(() => {
    const element = canvas.current;
    let step = false;
    drawSprite(element, walker.sprite, 'walk');
    const timer = window.setInterval(() => {
      step = !step;
      drawSprite(element, walker.sprite, step ? 'walk' : 'idle');
    }, 130);
    return () => window.clearInterval(timer);
  }, [walker.sprite]);

  return <span
    className="walker"
    aria-hidden="true"
    style={{
      left: `${walker.left}px`,
      top: `${walker.top}px`,
      '--dx': `${walker.dx}px`,
      '--dy': `${walker.dy}px`,
      '--walk-delay': `${walker.delay}ms`,
    }}
  >
    <span className={`walker-body ${walker.flip ? 'flip' : ''}`}>
      <canvas ref={canvas} className="pixel-person" width="12" height="16" />
    </span>
  </span>;
}

export default function Stage({ crew, speakers, bubbles, moves, focusRoom, onFocusRoom, note, fullscreen, onToggleFullscreen }) {
  const stage = useRef(null);
  const [lonely, setLonely] = useState([]);
  const [flight, setFlight] = useState(null);
  const [walkers, setWalkers] = useState([]);
  const measured = useRef(new Set());
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // A room with exactly one occupant. The orchestrator refuses to tick such a
  // room (see mitral/meeting.py invariant 2), so nothing else marks the state.
  const alone = ROOMS
    .map(([roomId]) => crew.filter(agent => agent.room === roomId))
    .filter(here => here.length === 1)
    .map(here => here[0].id);
  const aloneKey = alone.join(',');

  useEffect(() => {
    setLonely([]);
    if (!aloneKey) return undefined;
    const timer = window.setTimeout(() => setLonely(aloneKey.split(',')), LONELY_AFTER);
    return () => window.clearTimeout(timer);
  }, [aloneKey]);

  // Measure the note's flight the frame it is announced. Both ends are read off
  // the DOM, so a note crossing from the plenary to room-c just travels further
  // — there is no per-room special case.
  useLayoutEffect(() => {
    const root = stage.current;
    if (!note || !root) { setFlight(null); return; }
    const from = root.querySelector(`[data-agent="${note.from}"] .sprite-wrap`);
    const to = root.querySelector(`[data-agent="${note.to}"] .sprite-wrap`);
    if (!from || !to) { setFlight(null); return; }
    const base = root.getBoundingClientRect();
    const start = from.getBoundingClientRect();
    const end = to.getBoundingClientRect();
    setFlight({
      id: note.id,
      // The stage scrolls, so convert viewport deltas to content coordinates.
      left: start.left - base.left + root.scrollLeft + start.width / 2,
      top: start.top - base.top + root.scrollTop,
      dx: end.left - start.left + (end.width - start.width) / 2,
      dy: end.top - start.top,
    });
  }, [note?.id]);

  // Somebody changing rooms walks out. Measured the same way as the note: off
  // the DOM, from where they are standing now to the door of the room they are
  // standing in that leads where they are going. App.jsx only moves them into
  // the new room once the walk is over, so the sprite we hide here — and the
  // room we read off the DOM — is still their old seat while this runs.
  useLayoutEffect(() => {
    const root = stage.current;
    const live = new Set(moves.map(move => move.id));
    setWalkers(current => current.filter(walker => live.has(walker.move)));
    if (!root) return;
    const fresh = moves.filter(move => !measured.current.has(move.id));
    if (!fresh.length) return;
    const base = root.getBoundingClientRect();
    const made = [];
    for (const move of fresh) {
      measured.current.add(move.id);
      move.agents.forEach((agent, index) => {
        const from = root.querySelector(`[data-agent="${agent.id}"] .sprite-wrap`);
        if (!from) return;
        // A batch can set off from different rooms, so the door is per walker.
        const here = from.closest('[data-room]')?.dataset.room;
        const door = root.querySelector(`[data-room="${here}"] .room-door[data-to="${exitDoor(here, move.room)}"]`);
        if (!door) return;
        const end = door.getBoundingClientRect();
        const start = from.getBoundingClientRect();
        made.push({
          id: `${move.id}-${agent.id}`,
          move: move.id,
          sprite: agent.sprite,
          // Feet, not heads: everyone walks along the floor they were standing on.
          left: start.left - base.left + root.scrollLeft + start.width / 2,
          top: start.bottom - base.top + root.scrollTop,
          dx: end.left + end.width / 2 - (start.left + start.width / 2),
          dy: end.bottom - start.bottom,
          // Walking in a group, they file through the door rather than merging.
          delay: index * 130,
          flip: end.left + end.width / 2 < start.left + start.width / 2,
        });
      });
    }
    if (made.length) setWalkers(current => [...current, ...made]);
  }, [moves]);

  // Both ends of a walk light up: the door the movers leave by and the one they
  // come in through. Their room only changes when they arrive, so `crew` still
  // says where each of them set off from.
  const busy = new Set();
  for (const move of moves) {
    for (const mover of move.agents) {
      const from = crew.find(agent => agent.id === mover.id)?.room;
      if (!from || from === move.room) continue;
      busy.add(`${from}>${exitDoor(from, move.room)}`);
      busy.add(`${move.room}>${exitDoor(move.room, from)}`);
    }
  }

  return <section ref={stage} className="stage card" aria-label="Brainstorm stage">
    <StageDecor />
    <div className="stage-heading">
      <span className="stage-light" />
      <h2>Live brainstorm</h2>
      <small>{focusRoom ? 'Reading one room — click it again for everything' : 'Click a room to read only what was said in it'}</small>
      <button
        type="button"
        className="stage-full"
        aria-pressed={fullscreen}
        title={fullscreen ? 'Exit fullscreen' : 'Fill the window'}
        aria-label={fullscreen ? 'Exit fullscreen' : 'Fill the window'}
        onClick={onToggleFullscreen}
      >{fullscreen ? '✕' : '⛶'}</button>
    </div>
    <div className="rooms">
      {ROOMS.map(([roomId, label]) => {
        const here = crew.filter(agent => agent.room === roomId);
        const focused = focusRoom === roomId;
        return <div
          key={roomId}
          role="button"
          tabIndex={0}
          aria-pressed={focused}
          aria-label={`Read the ${label} transcript`}
          data-scene={SCENE_NAMES[roomId]}
          data-room={roomId}
          onClick={() => onFocusRoom(focused ? null : roomId)}
          onKeyDown={event => {
            if (event.key !== 'Enter' && event.key !== ' ') return;
            event.preventDefault();
            onFocusRoom(focused ? null : roomId);
          }}
          className={`room ${roomId} ${here.length ? '' : 'vacant'} ${focused ? 'focused' : ''} ${focusRoom && !focused ? 'dimmed' : ''}`}
        >
          <RoomDecor roomId={roomId} />
          {DOORS[roomId].map(to => <Door key={to} to={to} open={busy.has(`${roomId}>${to}`)} />)}
          <h3>{label}{focused && <span className="room-reading">reading</span>}</h3>
          {roomId === 'plenary' && <div className="table" aria-hidden="true" />}
          <div className="room-cast">
            {here.map(agent => <Avatar
              key={agent.id}
              agent={agent}
              speaking={speakers[roomId] === agent.id}
              bubble={bubbles[roomId]?.agent === agent.id ? bubbles[roomId] : null}
              thought={lonely.includes(agent.id) ? 'I feel lonely…' : null}
              // Their seat is held while the walking version of them is out.
              away={moves.some(move => move.room !== roomId && move.agents.some(mover => mover.id === agent.id))}
            />)}
          </div>
        </div>;
      })}
    </div>
    {walkers.map(walker => <Walker key={walker.id} walker={walker} />)}
    {flight && <span
      key={flight.id}
      className={`paper-note ${still ? 'still' : ''}`}
      aria-hidden="true"
      style={still
        // Reduced motion: no flight. The note simply appears where it landed,
        // which still says who received it.
        ? { left: `${flight.left + flight.dx}px`, top: `${flight.top + flight.dy}px` }
        : { left: `${flight.left}px`, top: `${flight.top}px`, '--dx': `${flight.dx}px`, '--dy': `${flight.dy}px` }}
    >
      <svg width="22" height="16" viewBox="0 0 11 8" shapeRendering="crispEdges">
        <rect width="11" height="8" rx="1" fill="#fdf6e3" />
        <path d="M0 1l5.5 4L11 1v1L5.5 6 0 2z" fill="#c9b98a" />
      </svg>
    </span>}
  </section>;
}
