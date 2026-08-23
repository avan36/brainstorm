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

/* --- Room scenery ----------------------------------------------------------
 * The plenary is always the hall: it is the room everyone comes back to, and a
 * stage that moved under you would be disorienting. The three breakout rooms
 * are dealt a place each from the pool below at the start of a session, so
 * within a run room-b is wherever you last saw it and between runs the panel
 * meets somewhere new.
 * Every scene is drawn in the same flat pixel idiom as the props above and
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

const Greenhouse = () => <svg className="room-scene" viewBox="0 0 120 60" preserveAspectRatio="xMidYMax slice" shapeRendering="crispEdges">
  <rect width="120" height="60" fill="#16302b" />
  <rect width="120" height="44" fill="#1f4038" />
  <circle cx="96" cy="13" r="6" fill="#ffeec2" />
  {/* glazing: the panes are the night, the frame is what you actually see */}
  {repeat(7, 20).map(x => <rect key={x} x={x} width="2" height="44" fill="#a9c9bd" />)}
  {[13, 27].map(y => <rect key={y} y={y} width="120" height="2" fill="#a9c9bd" />)}
  {/* baskets hung from the ridge */}
  {[26, 82].map(x => <g key={x}>
    <path d={`M${x} 0v7`} stroke="#8a7f6a" strokeWidth="1" />
    <path d={`M${x - 6} 7h12l-2 6h-8z`} fill="#8a5a3c" />
    <circle cx={x - 3} cy="7" r="4" fill="#3ba274" />
    <circle cx={x + 4} cy="8" r="3" fill="#2f7d5c" />
    <path d={`M${x - 4} 13v7M${x + 3} 13v5`} stroke="#3ba274" strokeWidth="1.5" />
  </g>)}
  {/* brick floor */}
  <rect y="44" width="120" height="16" fill="#4d3a30" />
  <rect y="44" width="120" height="2" fill="#6a5040" />
  <rect y="52" width="120" height="1" fill="#3b2b23" />
  {repeat(9, 14).map(x => <rect key={x} x={x} y="46" width="1" height="6" fill="#3b2b23" />)}
  {repeat(9, 14, 7).map(x => <rect key={`b${x}`} x={x} y="53" width="1" height="7" fill="#3b2b23" />)}
  {/* potting bench, seedlings coming along */}
  <rect x="8" y="33" width="46" height="3" fill="#9c7551" />
  <rect x="11" y="36" width="3" height="10" fill="#7a5a3c" />
  <rect x="48" y="36" width="3" height="10" fill="#7a5a3c" />
  {[12, 22, 32, 42].map(x => <g key={x}>
    <path d={`M${x} 27h8l-1 6h-6z`} fill="#c86b4a" />
    <circle cx={x + 4} cy="26" r="3" fill="#4fc08d" />
  </g>)}
  {/* watering can, and a fern that has outgrown its pot */}
  <rect x="96" y="38" width="11" height="8" fill="#7fa8b8" />
  <path d="M107 40l6-3v4z" fill="#7fa8b8" />
  <path d="M97 38q5-6 9 0" fill="none" stroke="#7fa8b8" strokeWidth="1.5" />
  <path d="M74 46V32M74 38l-6-5M74 40l6-6M74 33l-4-6M74 33l5-6" stroke="#3ba274" strokeWidth="2" fill="none" />
  <path d="M69 45h11l-2 9h-7z" fill="#c86b4a" />
</svg>;

const Diner = () => <svg className="room-scene" viewBox="0 0 120 60" preserveAspectRatio="xMidYMax slice" shapeRendering="crispEdges">
  <rect width="120" height="60" fill="#2a2040" />
  <rect width="120" height="28" fill="#372a52" />
  {repeat(13, 10).map(x => <rect key={x} x={x} width="1" height="28" fill="#2d2245" />)}
  {[9, 19].map(y => <rect key={y} y={y} width="120" height="1" fill="#2d2245" />)}
  {/* the window, and a wet street on the other side of it */}
  <rect x="6" y="4" width="40" height="20" fill="#131f36" />
  {[[12, 9], [22, 7], [31, 12], [40, 8]].map(([x, y]) => <rect key={x} x={x} y={y} width="2" height="2" fill="#ffe9a8" />)}
  <rect x="6" y="4" width="40" height="20" fill="none" stroke="#6b5a3e" strokeWidth="2" />
  {/* the sign is on, because the place is open, because it is always open */}
  <g className="neon">
    <path d="M58 8h13v8a5 5 0 0 1-5 5h-3a5 5 0 0 1-5-5z" fill="none" stroke="#ff7ab8" strokeWidth="2" />
    <path d="M71 10h4v5h-4" fill="none" stroke="#ff7ab8" strokeWidth="2" />
    <path d="M61 6V3M65 6V2M69 6V3" stroke="#74e5bc" strokeWidth="1.5" />
  </g>
  {/* pie case, one slice down */}
  <rect x="88" y="17" width="20" height="11" fill="#ffffff1f" stroke="#e6dccd" strokeWidth="1" />
  <rect x="90" y="24" width="16" height="3" fill="#e8687f" />
  <path d="M93 20h5l1 4h-7z" fill="#ffd166" />
  {/* checkerboard floor */}
  <rect y="44" width="120" height="16" fill="#e6dccd" />
  {[44, 52].map((y, row) => repeat(6, 20, row ? 10 : 0).map(x =>
    <rect key={`${y}-${x}`} x={x} y={y} width="10" height="8" fill="#3d3350" />))}
  {/* the counter, and three stools pulled up to it */}
  <rect y="28" width="120" height="16" fill="#2fb8a6" />
  <rect y="27" width="120" height="3" fill="#f0e7d8" />
  {repeat(12, 10).map(x => <rect key={x} x={x} y="33" width="6" height="8" fill="#2aa697" />)}
  {[16, 52, 88].map(x => <g key={x}>
    <rect x={x} y="43" width="12" height="4" rx="2" fill="#e8687f" />
    <rect x={x + 5} y="47" width="2" height="9" fill="#b9b2c9" />
    <rect x={x + 2} y="56" width="8" height="2" fill="#b9b2c9" />
  </g>)}
</svg>;

const Workshop = () => <svg className="room-scene" viewBox="0 0 120 60" preserveAspectRatio="xMidYMax slice" shapeRendering="crispEdges">
  <rect width="120" height="60" fill="#241f33" />
  <rect width="120" height="46" fill="#2d2740" />
  {/* strip light over the bench */}
  <rect x="62" y="3" width="50" height="3" fill="#ffe9a8" />
  <rect x="62" y="6" width="50" height="1" fill="#8a7f6a" />
  {/* pegboard, everything hung back in its own outline */}
  <rect x="6" y="6" width="48" height="30" fill="#8a6647" />
  {repeat(8, 6, 9).map(x => repeat(5, 6, 9).map(y =>
    <rect key={`${x}-${y}`} x={x} y={y} width="1" height="1" fill="#6b4f38" />))}
  <rect x="12" y="12" width="2" height="13" fill="#a8845c" />
  <rect x="9" y="10" width="8" height="4" fill="#b9b2c9" />
  <path d="M24 11h16l-2 6H24z" fill="#cfd6e6" />
  {repeat(8, 2, 25).map(x => <rect key={x} x={x} y="17" width="1" height="2" fill="#cfd6e6" />)}
  <rect x="44" y="11" width="3" height="14" fill="#e8687f" />
  <rect x="42" y="25" width="7" height="4" fill="#4c9be0" />
  {/* the bench: a vice at one end, a jar of screws at the other */}
  <rect x="60" y="30" width="58" height="4" fill="#b08a63" />
  <rect x="63" y="34" width="4" height="14" fill="#7a5a3c" />
  <rect x="111" y="34" width="4" height="14" fill="#7a5a3c" />
  <rect x="64" y="39" width="50" height="3" fill="#8a6647" />
  <rect x="58" y="26" width="8" height="5" fill="#6f7ba8" />
  <rect x="60" y="31" width="4" height="5" fill="#5b6884" />
  <rect x="100" y="24" width="8" height="6" fill="#ffffff22" />
  <rect x="100" y="23" width="8" height="2" fill="#d9a05b" />
  {/* bare boards, and the sawdust they made */}
  <rect y="46" width="120" height="14" fill="#5b4630" />
  <rect y="46" width="120" height="2" fill="#75593c" />
  {repeat(9, 14).map(x => <rect key={x} x={x} y="48" width="1" height="12" fill="#453421" />)}
  {[[20, 54], [30, 57], [46, 52], [78, 56], [92, 53]].map(([x, y]) =>
    <rect key={`${x}-${y}`} x={x} y={y} width="2" height="1" fill="#c9ab7d" />)}
  {/* offcuts stacked against the wall */}
  <rect x="24" y="40" width="22" height="6" fill="#9c7551" />
  <rect x="24" y="40" width="22" height="2" fill="#b08a63" />
</svg>;

const Observatory = () => <svg className="room-scene" viewBox="0 0 120 60" preserveAspectRatio="xMidYMax slice" shapeRendering="crispEdges">
  <rect width="120" height="60" fill="#0d0a20" />
  {/* the dome, and the strip of sky it is open on */}
  <path d="M2 48a58 46 0 0 1 116 0z" fill="#241d42" />
  <path d="M8 48Q14 16 52 6M112 48Q106 16 68 6" fill="none" stroke="#3c3268" strokeWidth="2" />
  <path d="M28 48Q32 22 52 13M92 48Q88 22 68 13" fill="none" stroke="#3c3268" strokeWidth="2" />
  <path d="M53 2h14v46H53z" fill="#080615" />
  {[[55, 9], [63, 15], [57, 24], [64, 33], [55, 40]].map(([x, y]) =>
    <rect key={`${x}-${y}`} x={x} y={y} width="2" height="2" fill="#ffe9a8" />)}
  <circle cx="60" cy="19" r="4" fill="#7fc3d6" />
  <path d="M55 19h10" stroke="#4d8fa5" strokeWidth="1" />
  {/* the chart they keep arguing over */}
  <rect x="86" y="18" width="24" height="18" fill="#1a1435" stroke="#6b5a3e" strokeWidth="1" />
  {[[90, 22], [98, 26], [104, 21], [94, 31], [106, 32]].map(([x, y]) =>
    <rect key={`${x}-${y}`} x={x} y={y} width="2" height="2" fill="#ffd166" />)}
  <path d="M91 23l8 4 6-5" fill="none" stroke="#4c9be0" strokeWidth="1" />
  {/* floor */}
  <rect y="46" width="120" height="14" fill="#2a2340" />
  <rect y="46" width="120" height="2" fill="#3c3268" />
  <ellipse cx="60" cy="55" rx="44" ry="5" fill="#6c4ce022" stroke="#ffffff14" strokeWidth="1" />
  {/* the telescope, aimed up through the slit */}
  <path d="M30 44 50 16l6 4-20 28z" fill="#8b74d1" />
  <path d="M48 13l9 6-3 4-9-6z" fill="#6d57ad" />
  <path d="M29 40l6 4-4 6-6-4z" fill="#6d57ad" />
  <rect x="34" y="34" width="4" height="13" fill="#5b4b8f" />
  <path d="M27 52l9-16 9 16z" fill="#4b3a7d" />
</svg>;

const Laundromat = () => <svg className="room-scene" viewBox="0 0 120 60" preserveAspectRatio="xMidYMax slice" shapeRendering="crispEdges">
  <rect width="120" height="60" fill="#232b40" />
  <rect width="120" height="46" fill="#2c3650" />
  {repeat(9, 14).map(x => <rect key={x} x={x} width="1" height="46" fill="#26304a" />)}
  <rect y="22" width="120" height="1" fill="#26304a" />
  {/* the strip light, which has never once been off */}
  <rect x="44" y="3" width="66" height="3" fill="#dff3ff" />
  <rect x="44" y="6" width="66" height="1" fill="#7f8aa6" />
  {/* three machines, the middle one still going */}
  {[6, 34, 62].map((x, i) => <g key={x}>
    <rect x={x} y="14" width="26" height="32" fill="#c3cde0" />
    <rect x={x + 2} y="16" width="22" height="5" fill="#8e9bb8" />
    {[4, 9, 14].map(dot => <rect key={dot} x={x + dot} y="18" width="2" height="2" fill="#3d4763" />)}
    <circle cx={x + 13} cy="33" r="9" fill="#8e9bb8" />
    <circle cx={x + 13} cy="33" r="7" fill="#151b2c" />
    {i === 1 && <g className="tumble">
      <rect x={x + 9} y="28" width="5" height="4" fill="#e8687f" />
      <rect x={x + 13} y="34" width="4" height="4" fill="#74e5bc" />
    </g>}
  </g>)}
  {/* the chairs nobody enjoys */}
  {[92, 106].map(x => <g key={x}>
    <rect x={x} y="28" width="11" height="12" rx="1" fill="#e09a2f" />
    <rect x={x - 1} y="39" width="13" height="3" fill="#c9822a" />
    <rect x={x} y="42" width="2" height="6" fill="#8e9bb8" />
    <rect x={x + 9} y="42" width="2" height="6" fill="#8e9bb8" />
  </g>)}
  {/* speckled floor */}
  <rect y="46" width="120" height="14" fill="#5a6076" />
  <rect y="46" width="120" height="2" fill="#6d7389" />
  {[[8, 50], [24, 55], [40, 49], [56, 57], [72, 52], [88, 56], [104, 51], [16, 58]].map(([x, y]) =>
    <rect key={`${x}-${y}`} x={x} y={y} width="2" height="1" fill="#78809b" />)}
</svg>;

const SCENES = {
  hall: Hall,
  boardwalk: Boardwalk,
  fireside: Fireside,
  rooftop: Rooftop,
  greenhouse: Greenhouse,
  diner: Diner,
  workshop: Workshop,
  observatory: Observatory,
  laundromat: Laundromat,
};

// Dealt without replacement, like the sprites' oddments are, so no two rooms on
// stage are the same place. App.jsx re-deals at the start of each session; a
// room keeps its scene for as long as that session lasts.
const BREAKOUTS = ['boardwalk', 'fireside', 'rooftop', 'greenhouse', 'diner', 'workshop', 'observatory', 'laundromat'];

export function dealScenes() {
  const deck = [...BREAKOUTS].sort(() => Math.random() - .5);
  return { plenary: 'hall', 'room-a': deck[0], 'room-b': deck[1], 'room-c': deck[2] };
}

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

export function RoomDecor({ scene }) {
  const Scene = SCENES[scene];
  return Scene ? <Scene /> : null;
}
