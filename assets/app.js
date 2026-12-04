const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

function toast(msg) {
  let t = $('.toast');
  if (!t) { t = document.createElement('div'); t.className = 'toast'; document.body.appendChild(t); }
  t.textContent = msg; t.classList.add('show');
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('show'), 2400);
}

async function api(path, body) {
  const o = body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {};
  const r = await fetch(path, o);
  try { return await r.json(); } catch { return { ok: false }; }
}

/* ---------- theme ---------- */
function initThemes() {
  const cur = localStorage.getItem('rihan_theme') || 'aurora';
  document.documentElement.dataset.theme = cur;
  $$('.th-chip').forEach(c => {
    if (c.dataset.th === cur) c.classList.add('active');
    c.onclick = () => {
      document.documentElement.dataset.theme = c.dataset.th;
      localStorage.setItem('rihan_theme', c.dataset.th);
      $$('.th-chip').forEach(x => x.classList.remove('active'));
      c.classList.add('active');
      api('/api/theme', { theme: c.dataset.th });
    };
  });
}
initThemes();

/* ---------- dashboard ---------- */
let SQUADS = [];
let PAUSED_ALL = false;

function statusPill(b) {
  if (b.cooldown > 0) return `<span class="pill p-cold">COOL ${b.cooldown}s</span>`;
  if (b.is_paused) return `<span class="pill p-paused">PAUSED</span>`;
  const s = (b.status || '').toUpperCase();
  if (s === 'IN_MATCH') return `<span class="pill p-match">IN MATCH</span>`;
  if (['ONLINE', 'SEARCHING', 'IN_TEAM'].includes(s)) return `<span class="pill p-online">LIVE</span>`;
  return `<span class="pill p-off">${s || 'IDLE'}</span>`;
}

function renderSquads(teams) {
  SQUADS = teams;
  const box = $('#squads');
  if (!teams.length) { box.innerHTML = `<div class="muted pad">কোনো স্কোয়াড নেই — উপরে Guild ID দিয়ে তৈরি করো।</div>`; return; }
  box.innerHTML = teams.map(t => `
    <div class="card pad" style="margin-bottom:14px">
      <div class="row" style="justify-content:space-between">
        <div>
          <div style="font-weight:800">Guild ${t.clan_id} <span class="pill p-off">${t.region}</span></div>
          <div class="muted">group ${t.group_id} · ${t.alive_bots}/${t.count} live</div>
        </div>
        <div class="row">
          <button class="sm ghost" data-a="pause" data-g="${t.group_id}">Pause</button>
          <button class="sm ghost" data-a="resume" data-g="${t.group_id}">Resume</button>
          <button class="sm ghost" data-a="restart" data-g="${t.group_id}">Restart</button>
          <button class="sm danger" data-a="delete" data-g="${t.group_id}">Delete</button>
        </div>
      </div>
      <div style="margin-top:12px">
        ${(t.bots_live || []).map(b => `
          <div class="botrow">
            <div style="flex:1">
              <div class="nm">${b.nickname || b.uid}</div>
              <div class="meta">UID ${b.uid} · matches ${b.matches_played} · +${b.gained_exp} exp</div>
            </div>
            ${statusPill(b)}
            <button class="sm ghost" data-tp="${b.uid}">${b.is_paused ? '▶' : '❚❚'}</button>
          </div>`).join('')}
      </div>
    </div>`).join('');

  $$('[data-a]').forEach(b => b.onclick = async () => {
    const a = b.dataset.a, g = b.dataset.g;
    if (a === 'delete') {
      if (!confirm('স্কোয়াড ডিলিট করবে?')) return;
      await api('/api/team/delete', { group_id: g }); toast('ডিলিট হয়েছে'); load(); return;
    }
    await api('/api/team/action', { group_id: g, action: a }); toast(a + ' ok'); load();
  });
  $$('[data-tp]').forEach(b => b.onclick = async () => {
    await api('/api/account/pause', { uid: b.dataset.tp }); load();
  });
}

async function load() {
  const s = await api('/api/stats');
  $('#s-acc').textContent = s.total_accounts || 0;
  $('#s-online').textContent = s.total_online || 0;
  $('#s-match').textContent = s.total_active_matches || 0;
  $('#s-glory').textContent = s.total_glory || 0;
  $('#s-mph').textContent = s.matches_per_hour || 0;
  $('#s-cd').textContent = Object.keys(s.cooldowns || {}).length;

  const logBox = $('#log');
  logBox.innerHTML = (s.logs || []).slice(-120).map(l =>
    `<div class="${l.level}">[${l.time}] ${l.message}</div>`).join('');
  logBox.scrollTop = logBox.scrollHeight;

  if (s.creating) {
    $('#prog').style.display = 'block';
    const p = s.create_meta || {};
    $('#prog-text').textContent = p.stage_text || 'working...';
    $('#prog-bar').style.width = Math.round(((p.done || 0) / Math.max(1, p.total || 1)) * 100) + '%';
  } else $('#prog').style.display = 'none';

  const t = await api('/api/teams');
  renderSquads(t.teams || []);
}

$('#create').onclick = async () => {
  const clan = $('#clan').value.trim(), region = $('#region').value, count = +$('#count').value;
  if (!clan) return toast('Guild ID দাও');
  const r = await api('/api/user/start_guild', { clan_id: clan, region, count });
  if (!r.ok) return toast(r.error || 'fail');
  toast('লঞ্চ হচ্ছে...'); load();
};

$('#pause-all').onclick = async () => { await api('/api/account/pause_all'); load(); };
$('#clear-log').onclick = async () => { await api('/api/logs/clear'); load(); };
$('#logout').onclick = async () => { await api('/api/auth/logout'); location.href = '/login'; };
$('#refresh').onclick = load;

setInterval(load, 3000);
load();