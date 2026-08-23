import { useRef, useState } from 'react';
import { uploadBrief } from '../api';
import { TOPICS } from '../topics';

export default function Setup({ topic, setTopic, panellists, setPanellists, mode, setMode, depth, setDepth, brief, setBrief, start, error }) {
  const fileInput = useRef(null);
  const [reading, setReading] = useState(false);
  const [briefError, setBriefError] = useState('');

  async function attach(file) {
    if (!file) return;
    setBriefError(''); setReading(true);
    try {
      const doc = await uploadBrief(file);
      setBrief(doc);
      // A brief and a topic answer different questions: the document is what
      // they read, the topic is what they are being asked to do with it. Only
      // overwrite a suggestion the user never touched — never their own words.
      setTopic(current => untouched(current) ? `Review “${doc.filename}” and decide what we should do` : current);
    } catch (exception) {
      setBriefError(exception.message);
    } finally {
      setReading(false);
      // Let the same file be picked again after a failure or a removal.
      if (fileInput.current) fileInput.current.value = '';
    }
  }

  return <main className="setup card">
    <p className="eyebrow">One stage for every way of thinking</p>
    <h1>What should the gang brainstorm?</h1>
    <p className="intro">Dream freely, make an idea practical, test its weak spots, and converge on a decision—all without leaving the stage.</p>
    <form className="topic-form" onSubmit={(event) => { event.preventDefault(); start(); }}>
      <input value={topic} onChange={(event) => setTopic(event.target.value)} aria-label="Brainstorm topic" />
      <button className="button" type="submit">Spawn the session</button>
    </form>

    <div className="brief-slot"
      onDragOver={event => event.preventDefault()}
      onDrop={event => { event.preventDefault(); attach(event.dataTransfer.files?.[0]); }}
    >
      <input
        ref={fileInput}
        type="file"
        accept="application/pdf,.pdf"
        className="visually-hidden"
        onChange={event => attach(event.target.files?.[0])}
      />
      {brief
        ? <p className="brief-chip">
            <span className="brief-name">📄 {brief.filename}</span>
            <small>{pageLabel(brief)}{brief.truncated ? ' · trimmed to fit' : ''} · on the table</small>
            <button type="button" className="brief-drop" onClick={() => { setBrief(null); setBriefError(''); }} aria-label="Remove the brief">✕</button>
          </p>
        : <button type="button" className="button secondary brief-add" disabled={reading} onClick={() => fileInput.current?.click()}>
            {reading ? '⏳ Reading the PDF…' : '📄 Attach a PDF brief'}
          </button>}
      <p className="brief-hint">
        {brief
          ? 'Everyone in the room reads it, quotes it, and argues about what it actually says.'
          : 'Optional — drop a PDF here and the panel will review and argue over it instead of a blank page.'}
      </p>
      {briefError && <p className="setup-error" role="alert">⚠️ {briefError}</p>}
    </div>

    <div className="setup-options">
      <label>Panellists
        <select value={panellists} onChange={event => setPanellists(Number(event.target.value))}>
          {[3, 4, 5, 6, 7, 8].map(n => <option key={n} value={n}>{n}</option>)}
        </select>
      </label>
      <label>Cast
        <select value={mode} onChange={event => setMode(event.target.value)}>
          <option value="grounded">Grounded colleagues</option>
          <option value="wild">Eccentric outsiders</option>
          <option value="politics">Office politics (slower)</option>
        </select>
      </label>
      <label>Depth
        <select value={depth} onChange={event => setDepth(event.target.value)}>
          <option value="fast">⚡ Fast take</option>
          <option value="deep">🔬 Deep dive</option>
        </select>
      </label>
    </div>
    <p className="intro">The panel is written from scratch by Claude every run—no two sessions have the same people in the room.</p>
    {error && <p className="setup-error" role="alert">⚠️ {error}</p>}
  </main>;
}

function pageLabel(brief) {
  if (brief.pages < brief.total_pages) return `first ${brief.pages} of ${brief.total_pages} pages`;
  return brief.total_pages === 1 ? '1 page' : `${brief.total_pages} pages`;
}

// The topic box starts life holding a random suggestion, so "did the user write
// this?" is exactly "is it still one of ours?". Checked against the real list
// rather than guessed at from the shape of the sentence — anything else
// eventually throws away something the user typed.
function untouched(current) {
  return !current.trim() || TOPICS.includes(current);
}
