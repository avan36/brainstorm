import { ACCESSORY_NAMES, makeSprite, QUIRK_NAMES } from './sprites';

// Map the backend's cognition trait onto one of the five sprite bodies.
const COGNITION_STANCE = {
  contrarian: 'skeptic', adversarial: 'skeptic', inversion: 'skeptic', historical: 'skeptic', subtractive: 'skeptic',
  analogical: 'dreamer', extrapolative: 'dreamer', 'resource-swap': 'dreamer',
  combinatorial: 'wildcard', simulation: 'wildcard', taxonomic: 'wildcard',
  narrative: 'advocate', ethnographic: 'advocate',
};

// The server describes who is on the panel; the pixel body is stage costume,
// picked client-side from how each panellist thinks.
// Oddments are dealt without replacement, like the traits are, so two panellists
// on stage together never carry the same prop. Panellists arrive one at a time,
// so the deck is module state rather than a local shuffle.
// The accessory is dealt from its own deck and never consulted about the body
// it lands on, so the party hat is as likely on a skeptic as on a dreamer.
let deck = [];
let dressUp = [];
const shuffled = names => [...names].sort(() => Math.random() - .5);
export function resetOddments() {
  deck = shuffled(QUIRK_NAMES);
  dressUp = shuffled(ACCESSORY_NAMES);
}
resetOddments();

export function decorateAgents(agents) {
  return agents.map(agent => ({
    ...agent,
    room: 'plenary',
    sprite: makeSprite(COGNITION_STANCE[agent.cognition] || 'pragmatist', deck.pop(), dressUp.pop()),
  }));
}
