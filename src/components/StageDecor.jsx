// Pure decoration: the furniture and knick-knacks that make the stage read as a
// room people hang out in rather than a grid of boxes. Nothing here is wired to
// state, so it is safe to rearrange — but keep it aria-hidden and
// pointer-events:none so it never gets between a user and an avatar.

const Plant = () => <svg width="46" height="62" viewBox="0 0 23 31" shapeRendering="crispEdges">
  <path d="M11 16V9" stroke="#2f7d5c" strokeWidth="2" />
  <path d="M11 12 6 8v4l5 4zM11 11l5-5v5l-5 4z" fill="#3ba274" />
  <path d="M11 9 8 3l3-2 3 2z" fill="#4fc08d" />
  <path d="M5 17h13l-2 11H7z" fill="#c86b4a" />
  <path d="M4 15h15v3H4z" fill="#e08a63" />
</svg>;

const Frame = ({ hue }) => <svg width="42" height="34" viewBox="0 0 21 17" shapeRendering="crispEdges">
  <rect width="21" height="17" rx="1" fill="#6b5a3e" />
  <rect x="2" y="2" width="17" height="13" fill={hue} />
  <path d="M2 15l5-6 3 3 4-5 5 8z" fill="#ffffff35" />
  <circle cx="6" cy="6" r="2" fill="#ffe9a8" />
</svg>;

// The house cat. Asleep through every deliberation, as is correct.
const Cat = () => <svg width="42" height="26" viewBox="0 0 21 13" shapeRendering="crispEdges">
  <path d="M4 12c0-4 3-6 6-6s6 2 6 6z" fill="#efd0a0" />
  <path d="M5 7 4 3l3 2zM12 5l3-2-1 4z" fill="#efd0a0" />
  <path d="M16 12c3 0 4-2 4-4" stroke="#efd0a0" strokeWidth="2" fill="none" />
  <path d="M7 9h2M12 9h2" stroke="#8a6b45" strokeWidth="1" />
  <circle cx="6" cy="10" r="1" fill="#e59aa8" />
  <circle cx="14" cy="10" r="1" fill="#e59aa8" />
</svg>;

const Mug = () => <svg width="20" height="18" viewBox="0 0 10 9" shapeRendering="crispEdges">
  <path d="M1 2h6v6H1z" fill="#fff" />
  <path d="M1 2h6v2H1z" fill="#e8687f" />
  <path d="M7 3h2v3H7z" fill="none" stroke="#fff" strokeWidth="1" />
</svg>;

const SPARKS = [[8, 22], [23, 12], [46, 8], [68, 15], [88, 26], [93, 54], [5, 48]];

export default function StageDecor() {
  return <div className="stage-decor" aria-hidden="true">
    <div className="garland" />
    <div className="frames"><Frame hue="#3b6ea5" /><Frame hue="#7a5cb8" /><Frame hue="#2f7d5c" /></div>
    <div className="plant left"><Plant /></div>
    <div className="plant right"><Plant /></div>
    <div className="cat"><Cat /></div>
    <div className="mug"><Mug /></div>
    {SPARKS.map(([x, y], index) => <span
      key={index}
      className="twinkle"
      style={{ left: `${x}%`, top: `${y}%`, animationDelay: `${index * .7}s` }}
    />)}
  </div>;
}

/* --- Per-room scenery ------------------------------------------------------
 * Each room id always gets the same place, so you learn the stage: the plenary
 * is the hall, room-a is the boardwalk, room-b the fireside, room-c the roof.
 * All four are drawn in the same flat pixel idiom as the props above and
 * stretched behind the cast with preserveAspectRatio="xMidYMax slice", which
 * crops from the top and keeps the floor — where the avatars stand — in frame.
 */

// Repeating verticals (plank seams, railing posts, skyline windows) are worth a
// helper: hand-writing twelve <rect>s per scene buries the shape in noise.
const repeat = (count, step, start = 0) => Array.from({ length: count }, (_, i) => start + i * step);

const Hall = () => <svg className="room-scene" viewBox="0 0 360 90" preserveAspectRatio="xMidYMax slice" shapeRendering="crispEdges">
  <rect width="360" height="90" fill="#241d42" />
  <rect width="360" height="34" fill="#2b2350" />
  <path d="M0 34h360v2H0z" fill="#3c3268" />
  {/* banner strung across the back wall */}
  <path d="M108 8h144v16H108z" fill="#6c4ce0" />
  <path d="M108 24l10 8V24zM252 24l-10 8V24z" fill="#523aa8" />
  <path d="M118 15h124v2H118z" fill="#ffffff33" />
  {repeat(7, 20, 122).map(x => <rect key={x} x={x} y="11" width="4" height="4" fill="#ffd166" />)}
  {/* wall clock, forever ten past the hour */}
  <circle cx="46" cy="20" r="9" fill="#3c3268" />
  <circle cx="46" cy="20" r="6" fill="#ede9ff" />
  <path d="M46 20v-4M46 20l3 2" stroke="#241d42" strokeWidth="1.5" fill="none" />
  {/* sconces */}
  {[300, 330].map(x => <g key={x}>
    <rect x={x} y="12" width="8" height="10" fill="#6b5a3e" />
    <rect x={x + 1} y="13" width="6" height="6" fill="#ffe9a8" />
  </g>)}
  {/* rug the whole assembly stands on */}
  <ellipse cx="180" cy="80" rx="140" ry="14" fill="#6c4ce033" stroke="#ffffff1a" strokeWidth="2" />
  {/* speaker's podium, stage right */}
  <path d="M306 52h26l-3 24h-20z" fill="#5a4a86" />
  <path d="M304 50h30v4h-30z" fill="#7059ad" />
</svg>;

const Boardwalk = () => <svg className="room-scene" viewBox="0 0 120 60" preserveAspectRatio="xMidYMax slice" shapeRendering="crispEdges">
  <rect width="120" height="12" fill="#3a2e63" />
  <rect y="6" width="120" height="6" fill="#5c4382" />
  <circle cx="97" cy="10" r="5" fill="#ffb56b" />
  {/* the sea, and three rows of chop catching the last of the light */}
  <rect y="12" width="120" height="8" fill="#255a70" />
  <path d="M0 12h120v1H0z" fill="#7fc3d6" />
  {[14, 16, 18].map((y, row) => repeat(8, 15, row * 5).map(x =>
    <rect key={`${y}-${x}`} x={x} y={y} width="6" height="1" fill="#3f8ba3" />))}
  {/* railing at the water's edge */}
  {repeat(6, 24, 6).map(x => <rect key={x} x={x} y="6" width="2" height="14" fill="#8a6647" />)}
  <rect y="8" width="120" height="2" fill="#8a6647" />
  <rect y="14" width="120" height="2" fill="#8a6647" />
  {/* a gull, because there is always a gull */}
  <path d="M70 3l4 3 4-3M84 1l3 2 3-2" stroke="#e9e2ff" strokeWidth="1.2" fill="none" />
  {/* Plank deck. It takes the lower two thirds because a sprite stands a fixed
      distance up from the room's bottom edge — its name and role sit below it —
      while the scene scales with the room: a shallower deck leaves the cast
      standing on the railing, out over the water. */}
  <rect y="20" width="120" height="40" fill="#6f5138" />
  <rect y="20" width="120" height="2" fill="#8a6647" />
  {repeat(13, 10).map(x => <rect key={x} x={x} y="22" width="1" height="38" fill="#543d2a" />)}
  {/* the bench they sit on to talk it out */}
  <rect x="30" y="30" width="60" height="3" fill="#9c7551" />
  <rect x="30" y="35" width="60" height="3" fill="#9c7551" />
  <rect x="28" y="39" width="64" height="4" fill="#b08a63" />
  <rect x="32" y="43" width="4" height="7" fill="#7a5a3c" />
  <rect x="84" y="43" width="4" height="7" fill="#7a5a3c" />
</svg>;

const Fireside = () => <svg className="room-scene" viewBox="0 0 120 60" preserveAspectRatio="xMidYMax slice" shapeRendering="crispEdges">
  <rect width="120" height="60" fill="#2b2143" />
  <rect y="44" width="120" height="16" fill="#46333a" />
  <ellipse cx="60" cy="53" rx="40" ry="7" fill="#6b3f52" />
  <ellipse cx="60" cy="53" rx="26" ry="4" fill="#8a5068" />
  {/* hearth */}
  <rect x="4" y="18" width="28" height="30" fill="#6a5682" />
  <rect x="2" y="15" width="32" height="5" fill="#8a76a6" />
  <rect x="9" y="26" width="18" height="22" fill="#191026" />
  <rect x="11" y="42" width="14" height="3" fill="#6b4a30" />
  <path className="flame" d="M14 42c0-5 4-6 4-11 2 4 5 5 5 11z" fill="#ff9d4a" />
  <ellipse className="firelight" cx="18" cy="50" rx="26" ry="9" fill="#ff9d4a22" />
  <path className="flame flame-core" d="M16 42c0-3 2-4 2-7 1 3 3 4 3 7z" fill="#ffe08a" />
  {/* bookshelf */}
  <rect x="92" y="12" width="26" height="34" fill="#5c4835" />
  {[16, 26, 36].map(y => <rect key={y} x="93" y={y} width="24" height="2" fill="#6b5a3e" />)}
  {['#e8687f', '#4c9be0', '#2fb8a6', '#e09a2f', '#9d85f2'].map((hue, i) =>
    <rect key={hue} x={95 + i * 4} y="18" width="3" height="8" fill={hue} />)}
  {['#7c5ce8', '#4fc08d', '#e8687f', '#4c9be0'].map((hue, i) =>
    <rect key={hue} x={96 + i * 4} y="29" width="3" height="7" fill={hue} />)}
  {/* two armchairs, drawn facing each other across the rug */}
  {[{ x: 30, flip: 1 }, { x: 74, flip: -1 }].map(({ x, flip }) => <g key={x} transform={flip < 0 ? `translate(${x + 16} 0) scale(-1 1) translate(-${x} 0)` : undefined}>
    <rect x={x} y="24" width="15" height="20" rx="2" fill="#6d57ad" />
    <rect x={x + 2} y="26" width="11" height="13" fill="#8b74d1" />
    <rect x={x - 3} y="34" width="5" height="12" rx="1" fill="#4b3a7d" />
    <rect x={x} y="43" width="15" height="5" fill="#4b3a7d" />
    <rect x={x + 1} y="48" width="3" height="4" fill="#33285a" />
    <rect x={x + 11} y="48" width="3" height="4" fill="#33285a" />
  </g>)}
</svg>;

const Rooftop = () => <svg className="room-scene" viewBox="0 0 120 60" preserveAspectRatio="xMidYMax slice" shapeRendering="crispEdges">
  <rect width="120" height="60" fill="#171233" />
  {[[10, 6], [28, 12], [52, 5], [74, 14], [96, 8], [112, 16], [40, 18]].map(([x, y]) =>
    <rect key={`${x}-${y}`} x={x} y={y} width="2" height="2" fill="#ffe9a8" />)}
  {/* the city, minding its own business */}
  {[[0, 26, 14], [16, 20, 12], [30, 30, 10], [42, 16, 16], [60, 28, 12], [74, 22, 14], [90, 32, 11], [103, 18, 17]].map(([x, y, w]) => <g key={x}>
    <rect x={x} y={y} width={w} height={40 - y + 14} fill="#241d4a" />
    {repeat(3, 5, y + 4).map(row => repeat(Math.max(1, Math.floor(w / 5)), 5, x + 2).map(col =>
      <rect key={`${row}-${col}`} x={col} y={row} width="2" height="2" fill={(row + col) % 3 ? '#3a3070' : '#ffd166'} />))}
  </g>)}
  {/* string lights along the parapet */}
  <path d="M0 8Q30 20 60 8Q90 20 120 8" fill="none" stroke="#6b5f8f" strokeWidth="1.5" />
  {[[15, 15, '#ffd166'], [30, 14, '#f48fb1'], [45, 15, '#74e5bc'], [75, 15, '#ffd166'], [90, 14, '#9d85f2'], [105, 15, '#74e5bc']].map(([x, y, hue]) =>
    <circle key={x} cx={x} cy={y} r="2" fill={hue} />)}
  {/* deck */}
  <rect y="44" width="120" height="16" fill="#4a3f2e" />
  <rect y="44" width="120" height="2" fill="#66573f" />
  {repeat(9, 14).map(x => <rect key={x} x={x} y="46" width="1" height="14" fill="#3a3123" />)}
  {/* planters */}
  {[2, 104].map(x => <g key={x}>
    <rect x={x} y="38" width="14" height="8" fill="#8a5a3c" />
    <circle cx={x + 4} cy="36" r="4" fill="#3ba274" />
    <circle cx={x + 10} cy="37" r="3" fill="#2f7d5c" />
  </g>)}
  {/* picnic table with a bench either side */}
  <rect x="36" y="42" width="48" height="4" fill="#9c7551" />
  <rect x="40" y="46" width="3" height="10" fill="#7a5a3c" />
  <rect x="77" y="46" width="3" height="10" fill="#7a5a3c" />
  <rect x="32" y="50" width="56" height="3" fill="#8a6647" />
</svg>;

const SCENES = { plenary: Hall, 'room-a': Boardwalk, 'room-b': Fireside, 'room-c': Rooftop };

// Which scene a room gets is fixed by its id — the point is that you recognise
// room-b as the fireside every run, not that it surprises you.
export const SCENE_NAMES = { plenary: 'hall', 'room-a': 'boardwalk', 'room-b': 'fireside', 'room-c': 'rooftop' };

/* --- The way out ---------------------------------------------------------- */
/* A door stands on the floor of the room it belongs to and leads to exactly one
 * other room — `to`. The plenary has one per breakout room, along its bottom
 * edge above them; a breakout room has the single door back. Stage.jsx measures
 * these to aim a walk, so they stay in the DOM even while shut. */
export function Door({ to, open }) {
  return <span className={`room-door ${open ? 'open' : ''}`} data-to={to} aria-hidden="true">
    <span className="door-hole" />
    <span className="door-panel" />
  </span>;
}

export function RoomDecor({ roomId }) {
  const Scene = SCENES[roomId];
  return Scene ? <Scene /> : null;
}
