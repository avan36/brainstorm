import { makeSprite, QUIRK_NAMES } from './sprites';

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
let deck = [];
export function resetOddments() { deck = [...QUIRK_NAMES].sort(() => Math.random() - .5); }
resetOddments();

export function decorateAgents(agents) {
  return agents.map(agent => ({
    ...agent,
    room: 'plenary',
    sprite: makeSprite(COGNITION_STANCE[agent.cognition] || 'pragmatist', deck.pop()),
  }));
}
