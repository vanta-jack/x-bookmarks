(() => {
'use strict';
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const PAGE = 50;
let DATA, RECS, BY_ID = new Map(), MINI, shown = PAGE, lastResults = [], lastTerms = [];
const state = { q:'', topics:[], type:'', lang:'', tr:false, offer:'', quote:false, ctx:'', from:'', to:'', sort:'rel', id:'' };

// ---------- hash state ----------
function readHash() {
  const p = new URLSearchParams(location.hash.replace(/^#/, ''));
  state.q = p.get('q') || '';
  state.topics = p.get('topics') ? p.get('topics').split('|') : [];
  state.type = p.get('type') || '';
  state.lang = p.get('lang') || '';
  state.tr = p.get('tr') === '1';
  state.offer = p.get('offer') || '';
  state.quote = p.get('quote') === '1';
  state.ctx = p.get('ctx') || '';
  state.from = p.get('from') || '';
  state.to = p.get('to') || '';
  state.sort = p.get('sort') || 'rel';
  state.id = p.get('id') || '';
}
function writeHash() {
  const p = new URLSearchParams();
  if (state.q) p.set('q', state.q);
  if (state.topics.length) p.set('topics', state.topics.join('|'));
  if (state.type) p.set('type', state.type);
  if (state.lang) p.set('lang', state.lang);
  if (state.tr) p.set('tr', '1');
  if (state.offer) p.set('offer', state.offer);
  if (state.quote) p.set('quote', '1');
  if (state.ctx) p.set('ctx', state.ctx);
  if (state.from) p.set('from', state.from);
  if (state.to) p.set('to', state.to);
  if (state.sort !== 'rel') p.set('sort', state.sort);
  if (state.id) p.set('id', state.id);
  const h = p.toString();
  history.replaceState(null, '', h ? '#' + h : location.pathname + location.search);
}
function syncControls() {
  $('#q').value = state.q; $('#f-type').value = state.type; $('#f-lang').value = state.lang; $('#f-tr').checked = state.tr; $('#f-offer').value = state.offer;
  $('#f-quote').checked = state.quote; $('#f-ctx').value = state.ctx; $('#f-from').value = state.from; $('#f-to').value = state.to; $('#f-sort').value = state.sort;
  document.querySelectorAll('#f-topics input').forEach(i => i.checked = state.topics.includes(i.value));
}

// ---------- text helpers ----------
function plain(md) {
  return md.replace(/^# .*\n/m, '').replace(/^> This is the post that was bookmarked.*$/gm, '').replace(/^> English translation not yet available.*$/gm, '').replace(/\[Post on X\]\([^)]*\)\n?/g, '').replace(/\[Quoted post on X\]\([^)]*\)\s*—?\s*/g, 'Quoted: ')
    .replace(/^## (.*)$/gm, '$1:').replace(/^>\s?/gm, '').replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/\[([^\]]*)\]\(([^)]*)\)/g, '$1').replace(/[*_`#]+/g, '').replace(/\s+/g, ' ').trim();
}
function termRegex(terms) {
  const t = [...new Set(terms.filter(x => x && x.length > 1))].sort((a, b) => b.length - a.length).map(x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  return t.length ? new RegExp('(' + t.join('|') + ')', 'ig') : null;
}
function highlight(text, re) { return re ? esc(text).replace(re, '<mark>$1</mark>') : esc(text); }
function mainText(body) {
  const i = body.indexOf('\n## Bookmarked post\n');
  if (i < 0) return plain(body);
  const rest = body.slice(i + 1), j = rest.indexOf('\n## ', 4);
  return plain((j < 0 ? rest : rest.slice(0, j)).replace(/^#{2,4} (English translation|Original \(.*\)|Bookmarked post)\s*$/gm, ''));
}
function snippet(r, re) {
  let t = r._main, start = 0;
  if (re) { re.lastIndex = 0; const m = re.exec(t); if (m) start = Math.max(0, m.index - 80); else { re.lastIndex = 0; const m2 = re.exec(r._plain); if (m2) { t = r._plain; start = Math.max(0, m2.index - 80); } } }
  let s = t.slice(start, start + 260);
  const out = (start > 0 ? '… ' : '') + s + (start + 260 < t.length ? ' …' : '');
  return highlight(out, re);
}
const AP = ['Jan.', 'Feb.', 'March', 'April', 'May', 'June', 'July', 'Aug.', 'Sept.', 'Oct.', 'Nov.', 'Dec.'];
const fmt = d => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(d || ''); return m ? `${AP[+m[2] - 1]} ${+m[3]}, ${m[1]}` : (d || '—'); };
const LANG_NAME = { en: 'English', zh: 'Chinese', ja: 'Japanese', ko: 'Korean', es: 'Spanish', pt: 'Portuguese', fr: 'French', id: 'Indonesian', vi: 'Vietnamese', fa: 'Persian', tr: 'Turkish', ar: 'Arabic', und: 'Undetermined' };
const langName = c => LANG_NAME[(c || 'und').split('-')[0]] || c;

// ---------- search + filters ----------
function passes(r) {
  if (state.topics.length && !r.topics.some(t => state.topics.includes(t))) return false;
  if (state.type && r.type !== state.type) return false;
  if (state.lang && r.language !== state.lang) return false;
  if (state.tr && !r.english_translated) return false;
  if (state.offer === 'ts' && !r.time_sensitive) return false;
  if (state.offer === 'live' && !(r.time_sensitive && r.offer_status === 'live')) return false;
  if (state.offer === 'expired' && !(r.time_sensitive && r.offer_status === 'expired')) return false;
  if (state.quote && !r.quoted_url) return false;
  if (state.ctx === 'reply' && !r.is_reply) return false;
  if (state.ctx === 'thread' && !r.thread_count_included) return false;
  if (state.ctx === 'replies' && !r.reply_count_included) return false;
  if (state.ctx === 'any' && !(r.is_reply || r.thread_count_included || r.reply_count_included || r.upstream_count_included)) return false;
  if (state.from && (!r.date_posted || r.date_posted < state.from)) return false;
  if (state.to && (!r.date_posted || r.date_posted > state.to)) return false;
  return true;
}
function run() {
  let rows, terms = [];
  const q = state.q.trim();
  if (q) {
    const hits = MINI.search(q, { prefix: true, fuzzy: t => t.length > 5 ? 0.15 : false, combineWith: 'AND', boost: { handle: 3, topics: 2 } });
    rows = []; for (const h of hits) { const r = BY_ID.get(h.id); if (passes(r)) { rows.push(r); } terms.push(...h.terms); }
    rows._score = new Map(hits.map(h => [h.id, h.score]));
    if (state.sort === 'rel') rows.sort((a, b) => rows._score.get(b.id) - rows._score.get(a.id));
  } else rows = RECS.filter(passes);
  const cmpNull = (x, y, dir) => (x == null) - (y == null) || (x == null ? 0 : dir * (x < y ? -1 : x > y ? 1 : 0));
  if (state.sort === 'date-desc' || (state.sort === 'rel' && !q)) rows = rows.slice().sort((a, b) => cmpNull(a.date_posted, b.date_posted, -1));
  else if (state.sort === 'date-asc') rows = rows.slice().sort((a, b) => cmpNull(a.date_posted, b.date_posted, 1));
  else if (state.sort === 'deadline-asc') rows = rows.slice().sort((a, b) => cmpNull(a.deadline, b.deadline, 1));
  else if (state.sort === 'deadline-desc') rows = rows.slice().sort((a, b) => cmpNull(a.deadline, b.deadline, -1));
  lastResults = rows; lastTerms = terms;
  renderList();
}
function badges(r) {
  let h = `<span class="badge lang" title="${esc(langName(r.language))}">${esc(r.language)}</span>`;
  if (r.english_translated) h += '<span class="badge tr" title="English translation shown first, original below">translated</span>';
  if (r.is_reply) h += '<span class="badge ctx" title="Reply: the upstream post is shown above it">reply</span>';
  if (r.thread_count_included) h += `<span class="badge ctx" title="Author's continuation of the thread is included">thread +${r.thread_count_included}</span>`;
  if (r.reply_count_included) h += `<span class="badge ctx" title="Sample of replies is included">${r.reply_count_included} replies</span>`;
  if (r.time_sensitive) {
    h += r.offer_status === 'expired' ? '<span class="badge expired">expired</span>' : r.offer_status === 'live' ? '<span class="badge live">live offer</span>' : '<span class="badge ts">time-sensitive</span>';
    h += r.deadline ? `<span class="badge ts">deadline ${esc(fmt(r.deadline))}</span>` : '<span class="badge type">no deadline stated</span>';
  }
  return h;
}
function renderList() {
  const re = termRegex(lastTerms);
  const rows = lastResults;
  $('#s-shown').textContent = rows.length.toLocaleString();
  $('#summary').textContent = `${rows.length.toLocaleString()} of ${RECS.length.toLocaleString()} bookmarks` + (state.q ? ` match “${state.q}”` : '');
  const list = $('#results');
  if (!rows.length) { list.innerHTML = '<li class="empty">No bookmarks match. Loosen a filter or change the query.</li>'; $('#more').hidden = true; return; }
  list.innerHTML = rows.slice(0, shown).map(r => `
    <li class="card" data-id="${esc(r.id)}" tabindex="0">
      <div class="meta"><span class="handle">${esc(r.author_handle)}</span><span>${fmt(r.date_posted)}</span><span class="badge type">${esc(r.type)}</span>${badges(r)}</div>
      <div class="snip">${snippet(r, re)}</div>
      <div class="chips">${r.topics.map(t => `<span class="chip">${esc(t)}</span>`).join('')}</div>
    </li>`).join('');
  $('#more').hidden = rows.length <= shown;
  $('#more').textContent = `Show more (${Math.min(PAGE, rows.length - shown)} of ${rows.length - shown} remaining)`;
}

// ---------- detail ----------
function linkify(v) { return /^https?:\/\//.test(v) ? `<a href="${esc(v)}" target="_blank" rel="noopener noreferrer">${esc(v)}</a>` : esc(v); }
function renderDetail(r) {
  const keys = [...r.yaml.matchAll(/^([A-Za-z_]+):/gm)].map(m => m[1]);
  const val = k => { const v = r[k]; if (Array.isArray(v)) return v.length ? '<ul>' + v.map(x => `<li>${linkify(x)}</li>`).join('') + '</ul>' : '<span style="color:var(--muted)">[ ] (none)</span>'; if (typeof v === 'boolean') return String(v); if (/^date_|^deadline$/.test(k)) return `${esc(fmt(v))} <span style="color:var(--muted)">(${esc(v)})</span>`; return linkify(v); };
  const dirty = marked.parse(r.body, { mangle: false, headerIds: false, breaks: true });
  const html = DOMPurify.sanitize(dirty, { ADD_ATTR: ['target'] });
  $('#detail').innerHTML = `
    <div class="dhead"><h2>${esc(r.author_handle)}</h2>
      <div class="meta"><span>${fmt(r.date_posted)}</span><span class="badge type">${esc(r.type)}</span>${badges(r)}
        <a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">Open on X ↗</a>
        <a href="${esc(DATA.repo)}/blob/main/bookmarks/${encodeURIComponent(r.file)}" target="_blank" rel="noopener noreferrer">${esc(r.file)} on GitHub ↗</a></div>
      <div class="chips">${r.topics.map(t => `<a class="chip" href="#topics=${encodeURIComponent(t)}">${esc(t)}</a>`).join('')}</div></div>
    <div class="fmwrap"><h3>Frontmatter (YAML properties)</h3>
      <table class="fm">${keys.map(k => `<tr><th>${esc(k)}</th><td>${val(k)}</td></tr>`).join('')}</table>
      <details class="raw"><summary>Raw YAML</summary><pre class="yaml">---\n${esc(r.yaml)}\n---</pre></details></div>
    <div class="body">${html}</div>`;
  $('#detail').querySelectorAll('.body a').forEach(a => { a.target = '_blank'; a.rel = 'noopener noreferrer'; });
  { let cur = ''; $('#detail').querySelectorAll('.body h2, .body h3').forEach(h => { if (h.tagName === 'H2') cur = h.textContent.trim().toLowerCase().replace(/[^a-z]+/g, '-'); else h.classList.add('in-' + cur); }); }
  $('#detail').querySelectorAll('.body h2').forEach(h => {
    const k = h.textContent.trim().toLowerCase().replace(/[^a-z]+/g, '-'); h.classList.add('sec', 'sec-' + k);
    if (k === 'bookmarked-post') { const n = h.nextElementSibling; if (n && n.tagName === 'BLOCKQUOTE') n.classList.add('marker'); h.insertAdjacentHTML('afterbegin', '<span class="star">★</span> '); }
  });
}
function showView() {
  const r = state.id && BY_ID.get(state.id);
  $('#list-view').hidden = !!r; $('#detail-view').hidden = !r;
  if (r) { renderDetail(r); document.title = `${r.author_handle} · VANTA Bookmarks Vault`; window.scrollTo(0, 0); }
  else document.title = 'VANTA Bookmarks Vault';
}

// ---------- init ----------
function buildTopics() {
  const counts = {}; RECS.forEach(r => r.topics.forEach(t => counts[t] = (counts[t] || 0) + 1));
  $('#f-topics').innerHTML = Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([t, n]) =>
    `<label class="topic"><input type="checkbox" value="${esc(t)}"> <span>${esc(t)}</span><span class="n">${n}</span></label>`).join('');
}
function buildLangs() {
  const c = {}; RECS.forEach(r => c[r.language] = (c[r.language] || 0) + 1);
  $('#f-lang').innerHTML = '<option value="">All languages</option>' + Object.entries(c).sort((a, b) => b[1] - a[1]).map(([l, n]) => `<option value="${esc(l)}">${esc(l)} · ${esc(langName(l))} (${n})</option>`).join('');
}
function changed() { shown = PAGE; writeHash(); run(); }
function bind() {
  let timer; $('#q').addEventListener('input', e => { state.q = e.target.value; clearTimeout(timer); timer = setTimeout(changed, 120); });
  $('#f-type').onchange = e => { state.type = e.target.value; changed(); };
  $('#f-lang').onchange = e => { state.lang = e.target.value; changed(); };
  $('#f-tr').onchange = e => { state.tr = e.target.checked; changed(); };
  $('#f-offer').onchange = e => { state.offer = e.target.value; changed(); };
  $('#f-quote').onchange = e => { state.quote = e.target.checked; changed(); };
  $('#f-ctx').onchange = e => { state.ctx = e.target.value; changed(); };
  $('#f-from').onchange = e => { state.from = e.target.value; changed(); };
  $('#f-to').onchange = e => { state.to = e.target.value; changed(); };
  $('#f-sort').onchange = e => { state.sort = e.target.value; changed(); };
  $('#f-topics').addEventListener('change', () => { state.topics = [...document.querySelectorAll('#f-topics input:checked')].map(i => i.value); changed(); });
  $('#reset').onclick = () => { Object.assign(state, { q:'', topics:[], type:'', lang:'', tr:false, offer:'', quote:false, ctx:'', from:'', to:'', sort:'rel', id:'' }); syncControls(); changed(); showView(); };
  $('#more').onclick = () => { shown += PAGE; renderList(); };
  const open = el => { const c = el.closest('.card'); if (c) { state.id = c.dataset.id; writeHash(); showView(); } };
  $('#results').addEventListener('click', e => { if (!e.target.closest('a')) open(e.target); });
  $('#results').addEventListener('keydown', e => { if (e.key === 'Enter') open(e.target); });
  $('#back').onclick = () => { state.id = ''; writeHash(); showView(); };
  window.addEventListener('hashchange', () => { readHash(); syncControls(); shown = PAGE; run(); showView(); });
}
async function init() {
  const res = await fetch('data/bookmarks.json'); DATA = await res.json();
  DATA.repo = DATA.repo || 'https://github.com/vanta-jack/x-bookmarks';
  RECS = DATA.records;
  RECS.forEach(r => { BY_ID.set(r.id, r); r._plain = plain(r.body); r._main = mainText(r.body); });
  MINI = new MiniSearch({
    fields: ['handle', 'topics', 'links', 'quoted', 'lang', 'text'], storeFields: [],
    extractField: (d, f) => d[f],
  });
  MINI.addAll(RECS.map(r => ({ id: r.id, handle: r.author_handle, topics: r.topics.join(' '), links: r.links.join(' '),
    quoted: [r.quoted_author_handle, r.quoted_url].filter(Boolean).join(' '), lang: [r.language, langName(r.language), r.english_translated ? 'translated' : ''].join(' '), text: r._plain })));
  $('#s-total').textContent = DATA.count.toLocaleString(); $('#s-live').textContent = DATA.live_offers.toLocaleString();
  buildTopics(); buildLangs(); bind(); readHash(); syncControls(); run(); showView();
  if (matchMedia('(max-width:860px)').matches) { $('#fwrap').open = false; document.querySelector('details.fgroup').open = false; }
  const sha = DATA.commit || 'unknown', short = sha.slice(0, 7);
  $('#foot').innerHTML = `Generated from commit ${sha !== 'unknown' ? `<a href="${esc(DATA.repo)}/commit/${esc(sha)}"><code>${esc(short)}</code></a>` : '<code>unknown</code>'} · built ${esc(fmt(DATA.generated_at))} ${esc(DATA.generated_at.slice(11, 16))} UTC · ${DATA.count.toLocaleString()} records parsed from YAML frontmatter · <a href="${esc(DATA.repo)}">repo</a>`;
}
init().catch(e => { document.body.insertAdjacentHTML('afterbegin', `<pre style="color:#ff7a7a;padding:20px">Failed to load data: ${esc(e)}</pre>`); });
})();
