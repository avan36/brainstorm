const OUTLINE = '#241e38';
const pick = values => values[Math.floor(Math.random() * values.length)];

// Chibi proportions on purpose: an oversized head, big eyes and one storybook
// prop each read as a *character*, where realistic proportions at 12x16 just
// read as a small blurry person.
// `hat` and `hand` are the two anchors every body publishes: the row a hat's
// brim rests on, and the row the arms are in. They are the whole reason an
// accessory can be worn by any of the five without knowing which one it is —
// the heads do not all start at the same row, and the arms do not either.
const TEMPLATES = {
  dreamer: {
    hat:2, hand:11,
    palette: { h:'#5b3fc4',H:'#7c5ce8',s:'#e8b88a',c:'#9d85f2',e:OUTLINE,m:'#b4543e',t:'#ffe08a',k:OUTLINE,w:'#fff' },
    idle:['.....t......','....hhh.....','...hhHHh....','..hHHHHHh...','.HHHHHHHHHH.','..ssssssss..','..seessees..','..swessews..','..sssmmsss..','...ssssss...','...cccccc...','..sccccccs..','...cccccc...','...cc..cc...','..kk....kk..','............'],
    blink:{6:'..ssssssss..',7:'..seessees..'}, talk:{8:'..ssmmmmss..',9:'...smmmms...'},
  },
  skeptic: {
    hat:2, hand:10,
    palette: { h:'#4a4238',s:'#efcfaf',c:'#64748b',e:OUTLINE,m:OUTLINE,g:'#d9c47a',k:OUTLINE,w:'#fff' },
    idle:['............','...hhhhhh...','..hhhhhhhh..','..hsssskkh..','..kkssssss..','..sesssgeg..','..ssssssgs..','..smmmmmms..','...ssssss...','...cccccc...','..sccccccs..','...cccccc...','...cccccc...','...cc..cc...','..kk....kk..','............'],
    blink:{5:'..sssssgsg..',6:'..skssssks..'}, talk:{7:'..ssmmmmss..',8:'...smmmms...'},
  },
  pragmatist: {
    hat:3, hand:11,
    palette: { a:'#e09a2f',A:'#b87716',l:'#8fd46a',s:'#a9714b',c:'#3e5c76',e:OUTLINE,m:OUTLINE,g:'#9aa3ae',k:OUTLINE,w:'#fff' },
    idle:['.....ll.....','.....l......','...aaaaaa...','..aaaaaaaa..','.AAAAAAAAAA.','..ssssssss..','..sesssses..','..ssssssss..','..sssmmsss..','...ssssss...','...cccccc...','..sccccccsg.','...cccccc.g.','...cc..cc...','..kk....kk..','............'],
    blink:{6:'..ssssssss..',7:'..skssssks..'}, talk:{8:'..ssmmmmss..',9:'...smmmms...'},
  },
  advocate: {
    hat:2, hand:10,
    palette: { h:'#2a2135',s:'#7a4a32',c:'#e86a8a',p:'#e8556d',e:OUTLINE,m:'#4a1d12',k:OUTLINE,w:'#fff' },
    idle:['.hh......hh.','.hhhhhhhhhh.','..hhhhhhhh..','..ssssssss..','..seessees..','..swessews..','..ssmmmmss..','...ssssss...','..pccccccp..','..pccccccp..','.spccccccps.','..pccccccp..','...cccccc...','...cc..cc...','..kk....kk..','............'],
    blink:{4:'..ssssssss..',5:'..skssssks..'}, talk:{6:'..smmmmmms..',7:'...smmmms...'},
  },
  wildcard: {
    hat:2, hand:9,
    palette: { s:'#3ecdba',t:'#ffd166',c:'#2b6e80',e:OUTLINE,m:OUTLINE,k:OUTLINE,w:'#fff' },
    idle:['...t....t...','...s....s...','..ssssssss..','.ssssssssss.','.seeseesees.','.ssssssssss.','..ssmmmmss..','..ssssssss..','...cccccc...','..sccccccs..','..sccccccss.','...cccccc.s.','...cccccc..s','...ss..ss...','..kk....kk..','............'],
    blink:{4:'.ssssssssss.',5:'.skkskkskks.'}, talk:{6:'..smmmmmms..',7:'..ssmmmmss..'},
  },
};

// One oddment each, dealt without replacement, so a panel of eight never reads
// as eight of the same doll. They only use pixels every body template leaves
// blank — column 0, column 11, and the floor beside the feet — so an oddment
// can never eat a face.
const QUIRKS = {
  sparks:  { palette:{ Q:'#ffe08a' }, rows:{ 1:'...........Q', 4:'Q', 8:'...........Q' } },
  mug:     { palette:{ Q:'#f2ede4', R:'#c05c4e', W:'#ffffff88' }, rows:{ 11:'.W', 12:'W', 13:'QQR', 14:'RR' } },
  cat:     { palette:{ Q:'#2a2135', R:'#1a1526', W:'#ffd166' }, rows:{ 12:'Q', 13:'QW', 14:'RR' } },
  plant:   { palette:{ Q:'#5cb85c', R:'#b5643c' }, rows:{ 12:'.Q', 13:'QQ', 14:'RR' } },
  bubbles: { palette:{ Q:'#8ed8ff' }, rows:{ 3:'...........Q', 6:'..........Q', 9:'...........Q' } },
  moth:    { palette:{ Q:'#f4a3c8', R:'#c96a9a' }, rows:{ 5:'...........Q', 6:'..........RQ' } },
  books:   { palette:{ Q:'#e0b25c', R:'#5c7ab8' }, rows:{ 12:'.Q', 13:'RR', 14:'QQ' } },
  duck:    { palette:{ Q:'#ffd166', R:'#e08a2f' }, rows:{ 13:'.QR', 14:'QQ' } },
};

export const QUIRK_NAMES = Object.keys(QUIRKS);

// Accessories know nothing about the body underneath. Each one is written
// against an anchor rather than a template — rows keyed by their offset from
// `hat` or `hand` — so every accessory fits every body and swapping one for
// another is `wearAccessory`, with nothing else to touch. They share four
// palette letters (X main, Y accent, Z shade, V spark), which is also why a
// sprite wears exactly one at a time.
const ACCESSORIES = {
  party:    { slot:'hat',  palette:{ X:'#f0629c',Y:'#ffe08a',Z:'#b8306e' },
              rows:{ '-2':'.....Y......', '-1':'....XXZ.....', 0:'...XYXXXZ...' } },
  crown:    { slot:'hat',  palette:{ X:'#ffd166',Y:'#ff6b8a' },
              rows:{ '-1':'...X.XX.X...', 0:'...XYXXYX...' } },
  flowers:  { slot:'hat',  palette:{ X:'#6bbf59',Y:'#ff9ec4' },
              rows:{ '-1':'....Y..Y....', 0:'...XXXXXX...' } },
  bow:      { slot:'hat',  palette:{ X:'#8ed8ff',Z:'#3f8fd0' },
              rows:{ '-1':'...XX..XX...', 0:'...XXZZXX...' } },
  confetti: { slot:'hand', palette:{ X:'#e6e9f2',Y:'#ffd166',Z:'#7a5cb8',V:'#74e5bc' },
              rows:{ '-4':'...........Y', '-3':'..........V.', '-2':'...........Y', '-1':'..........XX', 0:'..........ZX' },
              talk:{ '-7':'...........Y', '-6':'..........V.', '-5':'...........Y' } },
  balloon:  { slot:'hand', palette:{ X:'#ff6b8a',Z:'#e8e0f5' },
              rows:{ '-7':'..........XX', '-6':'..........XX', '-5':'..........X.', '-4':'..........Z.', '-3':'...........Z', '-2':'..........Z.', '-1':'...........Z' } },
  wand:     { slot:'hand', palette:{ Y:'#ffe08a',Z:'#a9714b',V:'#ffffff' },
              rows:{ '-3':'..........Y.', '-2':'.........YYY', '-1':'..........Y.', 0:'..........Z.' },
              talk:{ '-5':'...........V', '-4':'..........V.' } },
  cupcake:  { slot:'hand', palette:{ X:'#ffb3d1',Y:'#ff6b8a',Z:'#d9a066' },
              rows:{ '-1':'..........Y.', 0:'..........XX', 1:'..........ZZ' } },
};

export const ACCESSORY_NAMES = Object.keys(ACCESSORIES);

// The only function that has to change to put a different hat on someone.
// Nothing about the body it lands on is consulted beyond its two anchors.
export function wearAccessory(sprite, name) {
  const worn = ACCESSORIES[name];
  if (!worn) return { ...sprite, accessory: null, worn: null, wornTalk: null };
  const anchor = sprite[worn.slot];
  const place = rows => Object.fromEntries(
    Object.entries(rows).map(([offset, row]) => [anchor + Number(offset), row]));
  return {
    ...sprite,
    accessory: name,
    palette: { ...sprite.palette, ...worn.palette },
    worn: place(worn.rows),
    wornTalk: worn.talk ? place(worn.talk) : null,
  };
}

const SKINS = ['#e8b88a','#efcfaf','#c68b59','#a9714b','#7a4a32'];
const CREATURE_SKINS = ['#3ecdba','#b39ddb','#f48fb1','#8fd46a'];
const HAIR = [['#4a4238','#6b5f4e'],['#2a2135','#4a3b5c'],['#5b3fc4','#7c5ce8'],['#b4432f','#d96a4a'],['#26547c','#3e7cb1'],['#1e7a5a','#35a57e']];
const CLOTHES = ['#9d85f2','#64748b','#3e5c76','#e86a8a','#2b6e80','#c05c4e','#5c8a4e','#7a5cb8'];
const CAPS = [['#e09a2f','#b87716'],['#4c9be0','#2f6fa8'],['#e85c7a','#b23a54'],['#5cb85c','#3e8a3e']];
const CAPES = ['#e8556d','#f2a541','#5cc9c9','#b06cf2'];

export function makeSprite(stance, quirk, accessory) {
  const template = TEMPLATES[stance];
  const palette = { ...template.palette, c: pick(CLOTHES) };
  if (stance === 'wildcard') palette.s = pick(CREATURE_SKINS);
  else {
    palette.s = pick(SKINS);
    if (palette.h) [palette.h, palette.H] = pick(HAIR);
    if (stance === 'pragmatist') [palette.a, palette.A] = pick(CAPS);
    if (stance === 'advocate') palette.p = pick(CAPES);
  }
  const oddment = QUIRKS[quirk];
  const body = { ...template, palette: { ...palette, ...oddment?.palette }, quirk: oddment?.rows };
  return wearAccessory(body, accessory);
}

// No template draws a walk cycle, but the legs are always the last two rows —
// pushing each one a pixel outwards reads as a stride, so alternating `walk`
// with `idle` gives every sprite a two-frame gait for free.
const stride = row => row.slice(1, 6) + '..' + row.slice(6, 11);
const walking = sprite => ({ 13: stride(sprite.idle[13]), 14: stride(sprite.idle[14]) });

export function drawSprite(canvas, sprite, frame = 'idle') {
  const context = canvas.getContext('2d');
  const overrides = frame === 'walk' ? walking(sprite) : sprite[frame] || {};
  context.clearRect(0, 0, 12, 16);
  const paint = (row, y) => {
    [...row].forEach((pixel, x) => {
      if (!sprite.palette[pixel]) return;
      context.fillStyle = sprite.palette[pixel];
      context.fillRect(x, y, 1, 1);
    });
  };
  sprite.idle.forEach((baseRow, y) => paint(overrides[y] || baseRow, y));
  // Painted last, and outside the frame table, so the oddment survives talk,
  // blink and walk without every frame having to redraw it.
  Object.entries(sprite.quirk || {}).forEach(([y, row]) => paint(row, Number(y)));
  // The accessory is in front of everything, including the oddment. Its extra
  // rows only exist while the mouth is moving, so the cannon fires on the same
  // two-frame flip that animates talking.
  const worn = { ...sprite.worn, ...(frame === 'talk' ? sprite.wornTalk : null) };
  Object.entries(worn).forEach(([y, row]) => paint(row, Number(y)));
}
