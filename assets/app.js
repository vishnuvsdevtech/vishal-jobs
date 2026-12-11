/* Renders data/jobs.json. All filtering is client-side: the file is a few hundred
 * kilobytes, so there is nothing to gain from a backend. */
(() => {
  const $ = (s) => document.querySelector(s);
  const PAGE = 25;
  let DATA = null, view = [], shown = PAGE, selected = null;
  const state = { q: '', loc: '', region: 'all', seniority: 'all', fresh: 'all', sort: 'score' };

  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;' }[c]));
  const initials = (co) => (co || '?').replace(/[^A-Za-z ]/g, '').split(/\s+/).filter(Boolean)
    .slice(0, 2).map((w) => w[0].toUpperCase()).join('') || '?';

  const ago = (iso) => {
    if (!iso) return '';
    const d = (Date.now() - new Date(iso).getTime()) / 86400000;
    if (!isFinite(d) || d < 0) return '';
    if (d < 1) return 'today';
    if (d < 2) return '1 day ago';
    if (d < 30) return `${Math.round(d)} days ago`;
    return `${Math.round(d / 30)} mo ago`;
  };
  const days = (iso) => iso ? (Date.now() - new Date(iso).getTime()) / 86400000 : 9999;

  function apply() {
    const q = state.q.toLowerCase().trim(), loc = state.loc.toLowerCase().trim();
    view = DATA.jobs.filter((j) => {
      if (state.region !== 'all' && j.region !== state.region) return false;
      if (q && !(`${j.title} ${j.company || ''} ${(j.matched || []).join(' ')}`.toLowerCase().includes(q))) return false;
      if (loc && !(j.location || '').toLowerCase().includes(loc)) return false;
      const t = j.title.toLowerCase();
      if (state.seniority === 'lead' && !/(lead|staff|principal|head|architect)/.test(t)) return false;
      if (state.seniority === 'senior' && !/(senior|sr|lead|staff|principal|architect)/.test(t)) return false;
      if (state.fresh !== 'all' && days(j.posted) > Number(state.fresh)) return false;
      return true;
    });
    if (state.sort === 'new') view.sort((a, b) => days(a.posted) - days(b.posted));
    else if (state.sort === 'company') view.sort((a, b) => (a.company || '').localeCompare(b.company || ''));
    else view.sort((a, b) => b.score - a.score);
    shown = PAGE;
    renderList();
  }

  function renderList() {
    const slice = view.slice(0, shown);
    $('#list').innerHTML = slice.map((j, i) => {
      const idx = DATA.jobs.indexOf(j);
      const regionPill = j.region === 'India' ? '<span class="pill india">India</span>'
        : j.region === 'Remote (global)' ? '<span class="pill remote">Remote</span>'
        : j.region === 'Gulf' ? '<span class="pill">Gulf</span>'
        : j.region === 'Europe' ? '<span class="pill">Europe</span>' : '';
      const easy = /greenhouse|ashby|lever/i.test(j.source) ? '<span class="pill easy">Direct</span>' : '';
      const fresh = days(j.posted) <= 1 ? '<span class="pill new">New</span>' : '';
      return `<article class="job ${selected === idx ? 'on' : ''}" data-i="${idx}">
        <div class="logo-box">${esc(initials(j.company))}</div>
        <div>
          <h3>${esc(j.title)}</h3>
          <p class="co">${esc(j.company || 'Company not listed')}</p>
          <p class="loc">${esc(j.location || 'Location not listed')}</p>
          <div class="meta">${easy}${regionPill}${fresh}<span class="when">${ago(j.posted)}</span></div>
        </div>
      </article>`;
    }).join('');
    $('#empty').hidden = view.length > 0;
    $('#more').hidden = view.length <= shown;
    $('#count').textContent = `${view.length} roles`;
    document.querySelectorAll('.job').forEach((el) => el.onclick = () => open(+el.dataset.i));
  }

  function open(i) {
    selected = i;
    const j = DATA.jobs[i];
    if (!j) return;
    const pane = $('#detail');
    pane.innerHTML = `<div class="detail">
      <button class="backbtn" id="back">← Back to results</button>
      <div class="d-top">
        <div class="logo-box">${esc(initials(j.company))}</div>
        <div>
          <h1 class="d-title">${esc(j.title)}</h1>
          <p class="d-co">${esc(j.company || 'Company not listed')}</p>
          <p class="d-loc">${esc(j.location || 'Location not listed')} · ${esc(j.region || '')}</p>
        </div>
      </div>
      <div class="d-actions">
        <a class="apply" href="${esc(j.url)}" target="_blank" rel="noopener">Open posting</a>
        <button class="save" id="saveBtn">Save</button>
      </div>
      <div class="d-sec">
        <h4>Why this matched</h4>
        <div class="chips">${(j.matched || []).map((m) => `<span class="match">${esc(m)}</span>`).join('') ||
          '<span class="match">title match</span>'}</div>
      </div>
      ${j.salary ? `<div class="d-sec"><h4>Compensation</h4><p>${esc(j.salary)}</p></div>` : ''}
      <div class="d-sec">
        <h4>Posting details</h4>
        <dl class="dl">
          <dt>Source</dt><dd>${esc(j.source)}</dd>
          <dt>Posted</dt><dd>${j.posted ? esc(new Date(j.posted).toISOString().slice(0, 10)) + ' · ' + ago(j.posted) : 'not stated'}</dd>
          <dt>Region</dt><dd>${esc(j.region || '—')}</dd>
          <dt>Match score</dt><dd>${j.score}</dd>
        </dl>
      </div>
      <div class="d-sec">
        <h4>Description</h4>
        <p>${j.desc ? esc(j.desc.slice(0, 1400)) + (j.desc.length > 1400 ? '…' : '') : 'This source does not pass a description through its API — open the posting for the full text.'}</p>
      </div>
      <div class="notice">Apply on the company's own site. Nothing here is auto-submitted, and no application leaves this page.</div>
    </div>`;
    pane.classList.add('show');
    $('#back').onclick = () => pane.classList.remove('show');
    const sb = $('#saveBtn');
    const key = 'saved.v1';
    const saved = new Set(JSON.parse(localStorage.getItem(key) || '[]'));
    if (saved.has(j.url)) { sb.textContent = 'Saved'; sb.style.color = 'var(--blue)'; }
    sb.onclick = () => {
      const s = new Set(JSON.parse(localStorage.getItem(key) || '[]'));
      s.has(j.url) ? s.delete(j.url) : s.add(j.url);
      localStorage.setItem(key, JSON.stringify([...s]));
      sb.textContent = s.has(j.url) ? 'Saved' : 'Save';
    };
    renderList();
    if (window.innerWidth > 1000) pane.scrollTop = 0;
  }

  /* wiring */
  $('#q').oninput = (e) => { state.q = e.target.value; apply(); };
  $('#loc').oninput = (e) => { state.loc = e.target.value; apply(); };
  $('#searchForm').onsubmit = (e) => e.preventDefault();
  document.querySelectorAll('.chip').forEach((c) => c.onclick = () => {
    document.querySelectorAll('.chip').forEach((x) => x.classList.toggle('on', x === c));
    state.region = c.dataset.region; apply();
  });
  ['seniority', 'fresh', 'sortby'].forEach((id) => {
    const el = $('#' + id);
    el.onchange = () => { state[id === 'sortby' ? 'sort' : id] = el.value; apply(); };
  });
  $('#more').onclick = () => { shown += PAGE; renderList(); };

  fetch('data/jobs.json?t=' + Date.now())
    .then((r) => r.json())
    .then((d) => {
      DATA = d;
      $('#updated').textContent = 'updated ' + new Date(d.generated_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
      $('#stats').textContent = `${d.total_fetched.toLocaleString('en-IN')} fetched · ${d.total_unique.toLocaleString('en-IN')} unique · ${d.total_matched} matched`;
      apply();
      document.documentElement.dataset.ready = '1';
    })
    .catch((e) => { $('#list').innerHTML = `<p class="empty">Could not load jobs.json — ${esc(e.message)}</p>`; });
})();
