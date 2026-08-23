import { useEffect, useRef } from 'react';
import Markdown from './Markdown';

// How long after an entry was added it still counts as "just arrived". Playback
// beats are 500-1400ms apart (see DELAYS in App.jsx), so the line appended on
// this render is the only one inside the window — everything else is backlog.
const FRESH_MS = 900;

export function Transcript({ entries, onCopy, copied, focusRoom, focusLabel, onClearFocus, expanded, onToggleExpanded }) {
  const list = useRef(null);
  const previous = useRef({ room: focusRoom, count: entries.length });
  useEffect(() => {
    const element = list.current;
    if (!element) return;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const was = previous.current;
    previous.current = { room: focusRoom, count: entries.length };
    const switched = was.room !== focusRoom;
    const grew = entries.length > was.count;
    if (!switched && !grew) return;
    // Reading a room is walking in on a conversation already in progress: jump
    // to the live edge so the backlog is simply *there*. Smooth-scrolling a
    // room's whole history makes it look like it is being replayed at you.
    element.scrollTo({ top: element.scrollHeight, behavior: switched || reduced ? 'auto' : 'smooth' });
  }, [entries.length, focusRoom]);
  const now = performance.now();
  return <aside className="transcript card">
    <h2>{focusRoom ? focusLabel : 'Chat'} <span className="chat-actions"><button type="button" className="expand-chat" onClick={onToggleExpanded} aria-label={expanded ? 'Restore chat drawer' : 'Expand chat drawer'} title={expanded ? 'Restore chat drawer' : 'Expand chat drawer'}>{expanded ? '↘' : '↗'}</button><button type="button" className="copy-log" onClick={onCopy} disabled={!entries.length}>{copied ? '✓ Copied' : '⧉ Copy log'}</button></span></h2>
    {focusRoom && <button type="button" className="room-filter" onClick={onClearFocus}>
      Only what was said in {focusLabel} <span>✕ all rooms</span>
    </button>}
    <div ref={list} className="transcript-list" aria-live="polite">
      {!entries.length && focusRoom && <p className="empty">Nothing has been said in {focusLabel} yet.</p>}
      {entries.map(entry => <div className={`entry ${entry.type || ''} ${entry.at != null && now - entry.at < FRESH_MS ? 'fresh' : ''}`} key={entry.id} style={{ '--entry': entry.color }}>
        {entry.room && !focusRoom && <span className="room-tag">{entry.room}</span>}
        {entry.who && <strong>{entry.who}: </strong>}<Markdown text={entry.text} />
      </div>)}
    </div>
  </aside>;
}

export function IdeaBoard({ ideas, winner }) {
  return <section className="board card">
    <h2>Proposal board <span>{ideas.length} {ideas.length === 1 ? 'proposal' : 'proposals'}</span></h2>
    <div className="idea-shelf">
      {!ideas.length && <p className="empty">Proposals from every room get pinned here…</p>}
      {ideas.map(idea => <article className={`note ${winner === idea.pid ? 'winner' : ''}`} key={idea.id} style={{ '--note-accent': idea.color }}>
        <strong>{idea.pid && <b className="proposal-id">{idea.pid}</b>}{idea.title} <span>· {idea.author}</span></strong>
        <div className="note-body"><Markdown text={idea.text} /></div>
        <footer>
          <span className="note-room">{idea.carried ? '📌 carried to plenary' : idea.room}</span>
          {idea.votes > 0 && <span className="note-votes">▲ {idea.votes}</span>}
        </footer>
      </article>)}
    </div>
  </section>;
}
