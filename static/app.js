// zmr-cockpit — page principale : état du mineur, compte pool, gains, historique, paramètres, optimisation.
// Licence AGPL-3.0. Créé par Arnaud (Patart50).

import { $, h, fill, api, announce, fmtHr, fmtAgo, fmtDuration, fmtDiff, fmtAmount, nf0, nf1 } from './util.js';
import { lineChart } from './charts.js';
import { renderSupport } from './apropos.js';

const OFFICIAL = { host: 'stratum.zecnero.org', tls: 3334, plain: 3333,
  fingerprint: '7b9008238d300004c54c1aa4652eaeca6a75263f0bbc0fb37216f329b5fbeb19' };
const PERIODS = [['1h', '1 h'], ['24h', '24 h'], ['7d', '7 j'], ['30d', '30 j'], ['1y', '1 an']];

let state = null;
let period = localStorage.getItem('zmr-period') || '24h';
let bestHr = 0;
let toastTimer;

function toast(msg, ok = true) {
  const t = $('toast');
  t.textContent = msg;
  t.className = `toast ${ok ? '' : 'toast-error'}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add('hidden'), ok ? 4000 : 15000);
  announce(msg);
}

async function action(path, body, busyBtn) {
  if (busyBtn) busyBtn.disabled = true;
  try {
    const out = await api(path, { method: 'POST', body });
    if (out.message) toast(out.message);
    return out;
  } catch (e) {
    toast(e.message, false);
    return null;
  } finally {
    if (busyBtn) busyBtn.disabled = false;
    refresh();
  }
}

function metric(label, value, cls) {
  return [h('dt', {}, label), h('dd', { class: cls || null }, value)];
}

// ---------------- Rendu ----------------
function renderNotices(s) {
  const n = [];
  if (!s.config.address) {
    n.push(h('div', { class: 'notice' }, h('strong', {}, '1.'),
      h('span', {}, 'Renseignez votre adresse de paiement nu1… dans ',
        h('button', { class: 'linklike', type: 'button', onclick: openSettings }, '⚙ Paramètres'), '.')));
  }
  if (!s.miner.installed) {
    n.push(h('div', { class: 'notice' }, h('strong', {}, s.config.address ? '1.' : '2.'),
      h('span', {}, 'Téléchargez le mineur officiel xmrig-zecnero (bouton dans ',
        h('button', { class: 'linklike', type: 'button', onclick: openSettings }, '⚙ Paramètres'), ').')));
  }
  if (s.miner.install.busy) n.push(h('div', { class: 'notice' }, h('span', {}, 'Téléchargement et vérification du mineur…')));
  if (s.miner.install.error) n.push(h('div', { class: 'notice notice-error' }, h('strong', {}, 'Mineur :'), h('span', {}, s.miner.install.error)));
  const live = s.miner.live;
  if (live && live.hugepages_pct !== null && live.hugepages_pct < 100) {
    n.push(h('div', { class: 'notice' }, h('strong', {}, 'Huge pages :'),
      h('span', {}, `${live.hugepages_pct} % seulement, hashrate réduit. `,
        h('button', { class: 'linklike', type: 'button', onclick: openOptimize }, 'Voir comment les activer'), '.')));
  }
  if (s.pool.stats && s.pool.stats.warning) n.push(h('div', { class: 'notice' }, h('strong', {}, 'Pool :'), h('span', {}, s.pool.stats.warning)));
  fill($('notices'), n);
}

function renderMiner(s) {
  const m = s.miner;
  const live = m.live;
  const pill = $('miner-pill');
  pill.className = `pill ${m.running ? (live ? 'pill-ok' : 'pill-wait') : 'pill-off'}`;
  pill.textContent = m.running ? (live ? 'Mineur en marche' : 'Mineur : démarrage…') : 'Mineur arrêté';
  $('btn-start').classList.toggle('hidden', m.running);
  $('btn-stop').classList.toggle('hidden', !m.running);
  $('miner-sub').textContent = `${s.threads} threads · ${s.cpu.model}`;
  const hr = live ? (live.hr60s ?? live.hr10s) : null;
  if (hr) bestHr = Math.max(bestHr, live.hr_max || 0, hr);
  $('hr-main').textContent = fmtHr(hr);
  const pct = hr && bestHr ? Math.min(1, hr / bestHr) : 0;
  $('gauge-arc').style.strokeDashoffset = String(314.16 * (1 - pct));
  $('gauge').setAttribute('aria-label', `Hashrate ${fmtHr(hr)}, ${Math.round(pct * 100)} % du meilleur relevé`);
  if (!live) {
    fill($('miner-metrics'), metric('État', m.running ? 'Démarrage, préparation du dataset RandomX…' : 'Arrêté'),
      metric('Mineur', m.installed ? `xmrig-zecnero (${m.release})` : 'non installé'));
    return;
  }
  const rej = live.rejected ? h('span', { class: 'loss' }, ` · ${nf0.format(live.rejected)} rejetées`) : '';
  fill($('miner-metrics'),
    metric('10 s · 15 min', `${fmtHr(live.hr10s)} · ${fmtHr(live.hr15m)}`),
    metric('Meilleur', fmtHr(live.hr_max)),
    metric('Shares acceptées', h('span', {}, nf0.format(live.accepted), rej)),
    metric('Difficulté', fmtDiff(live.diff)),
    metric('Pool', h('span', {}, live.pool || '—', live.tls ? h('span', { class: 'badge' }, 'TLS') : '')),
    metric('Ping · connecté depuis', `${live.ping ? `${nf0.format(live.ping)} ms` : '—'} · ${fmtDuration(live.pool_uptime)}`),
    metric('Huge pages', live.hugepages_pct === null ? '—' : `${live.hugepages_pct} %`, live.hugepages_pct === 100 ? 'gain' : 'warn'),
    metric('MSR', live.msr === true || (live.msr && live.msr !== 'none') ? 'appliqué' : 'non appliqué'),
    metric('En marche depuis', fmtDuration(live.uptime)));
}

function renderPool(s) {
  const p = s.pool;
  const body = $('pool-body');
  $('pool-sub').textContent = p.official ? 'pool.zecnero.org' : 'pool personnalisée';
  if (!p.official) {
    fill(body, h('p', { class: 'muted' }, 'Les statistiques de compte ne sont lues que pour la pool officielle. Consultez le site de votre pool.'));
    return;
  }
  if (!s.config.address) {
    fill(body, h('p', { class: 'muted' }, 'Renseignez votre adresse pour voir votre solde.'));
    return;
  }
  const a = p.account;
  if (!a) {
    fill(body, h('p', { class: 'muted' }, p.account_error ? `Pool injoignable : ${p.account_error}` : 'Lecture du compte…'));
    return;
  }
  const min = p.stats && p.stats.min_payment ? fmtAmount(p.stats.min_payment, 'ZMR') : '0,5 ZMR';
  const workers = a.workers.length
    ? h('div', { class: 'table-wrap' }, h('table', { class: 'small' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Worker'), h('th', { scope: 'col' }, 'Hashrate'),
        h('th', { scope: 'col' }, '1 h'), h('th', { scope: 'col' }, 'Dernière share'))),
      h('tbody', {}, a.workers.map((w) => h('tr', { class: w.name === p.worker ? 'me' : null },
        h('td', {}, w.name || '(sans nom)', w.name === p.worker ? h('span', { class: 'badge' }, 'ce PC') : ''),
        h('td', {}, fmtHr(w.hashrate)), h('td', {}, fmtHr(w.hashrate_1h)), h('td', {}, fmtAgo(w.last_share, s.now)))))))
    : h('p', { class: 'muted small' }, 'Aucun worker vu par la pool pour l’instant (quelques minutes après le démarrage).');
  fill(body,
    h('dl', { class: 'metrics' },
      metric('Disponible', fmtAmount(a.balance, 'ZMR'), 'big'),
      metric('Immature', fmtAmount(a.immature, 'ZMR')),
      metric('Payé', fmtAmount(a.paid, 'ZMR')),
      metric('En cours d’envoi', fmtAmount(a.in_flight, 'ZMR')),
      metric('Hashrate vu par la pool', `${fmtHr(a.hashrate)} · 1 h ${fmtHr(a.hashrate_1h)}`),
      metric('Blocs trouvés', nf0.format(a.blocks_found || 0))),
    workers,
    h('p', { class: 'muted small' }, `Paiement automatique à partir de ${min}. Lu ${fmtAgo(p.account_ts, s.now)}${p.account_error ? ` (dernière erreur : ${p.account_error})` : ''}.`));
}

function renderEco(s) {
  const st = s.pool.stats;
  const e = s.economics;
  const eur = (v) => (v === null ? '—' : fmtAmount(v, '€'));
  $('eco-sub').textContent = st ? `bloc ${nf0.format(st.height || 0)}` : '';
  fill($('eco-metrics'),
    metric('Hashrate du réseau', st ? fmtHr(st.net_hashrate) : '—'),
    metric('Hashrate de la pool', st ? `${fmtHr(st.pool_hashrate)} · ${nf0.format(st.pool_miners || 0)} mineurs` : '—'),
    metric('Récompense par bloc', st ? fmtAmount(st.reward, 'ZMR') : '—'),
    metric('Gains estimés / jour', e.zmr_day ? fmtAmount(e.zmr_day, 'ZMR') : '—', 'big'),
    metric('Soit', eur(e.eur_day)),
    metric('Électricité / jour', e.power_eur_day === null ? '—' : `${eur(e.power_eur_day)} (${fmtAmount(e.kwh_day, 'kWh')})`),
    metric('Net / jour', eur(e.net_eur_day), e.net_eur_day && e.net_eur_day.startsWith('-') ? 'loss' : 'gain'));
  $('eco-note').textContent = st
    ? `Moyenne statistique : votre part du hashrate réseau × ${nf0.format(86400 / (st.block_time || 75))} blocs par jour, moins ${nf1.format(st.fee || 0)} % de frais de pool et 3 % de part fondateur. Les gains réels varient.`
    : (s.pool.stats_error ? `Statistiques de la pool indisponibles : ${s.pool.stats_error}` : '');
}

async function renderHistory() {
  try {
    const d = await api(`/api/history?period=${period}`);
    const series = [{ label: 'Mesuré par le mineur', values: d.hr.map((v) => (v === null ? null : v / 1000)) }];
    if (d.pool_hr.some((v) => v !== null)) series.push({ label: 'Vu par la pool', values: d.pool_hr.map((v) => (v === null ? null : v / 1000)) });
    fill($('chart'), lineChart({ title: 'Hashrate', unit: 'kH/s', times: d.times, series, fmt: (v) => nf1.format(v),
      zero: true, range: d.range, gap: d.bucket * 3, width: 960, height: 240 }));
  } catch (e) {
    fill($('chart'), h('p', { class: 'muted' }, e.message));
  }
}

function renderPeriods() {
  fill($('periods'), PERIODS.map(([k, label]) => h('button', {
    class: `btn btn-small ${k === period ? 'btn-primary' : ''}`, type: 'button', 'aria-pressed': String(k === period),
    onclick: () => { period = k; localStorage.setItem('zmr-period', k); renderPeriods(); renderHistory(); },
  }, label)));
}

async function renderLog() {
  if (!$('log-box').open) return;
  try {
    const d = await api('/api/log');
    const pre = $('log');
    const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 30;
    pre.textContent = d.lines.join('\n') || 'Journal vide : le mineur n’a pas encore tourné.';
    if (atBottom) pre.scrollTop = pre.scrollHeight;
  } catch { /* état suivant */ }
}

async function refresh() {
  try {
    state = await api('/api/state');
  } catch (e) {
    $('miner-pill').className = 'pill pill-off';
    $('miner-pill').textContent = 'Cockpit injoignable';
    return;
  }
  const s = state;
  $('app-version').textContent = `v${s.version}`;
  $('top-meta').textContent = s.config.address
    ? `Paiement sur ${s.config.address.slice(0, 10)}…${s.config.address.slice(-6)} · worker ${s.config.worker || '—'}`
    : 'Pool officielle, sans nœud à installer.';
  renderNotices(s);
  renderMiner(s);
  renderPool(s);
  renderEco(s);
  renderLog();
  if ($('dlg-settings').open) renderMinerStatus(s);
}

// ---------------- Paramètres ----------------
function poolRow(p, i) {
  const row = h('fieldset', { class: 'pool-row' },
    h('legend', {}, `Pool ${i + 1}`),
    h('div', { class: 'row-pool' },
      h('label', { class: 'field' }, h('span', {}, 'Nom'), h('input', { 'data-k': 'name', value: p.name || '' })),
      h('label', { class: 'field grow' }, h('span', {}, 'Hôte'), h('input', { 'data-k': 'host', value: p.host || '', spellcheck: 'false' })),
      h('label', { class: 'field port' }, h('span', {}, 'Port'), h('input', { 'data-k': 'port', type: 'number', min: 1, max: 65535, value: p.port || '' }))),
    h('div', { class: 'row-pool' },
      h('label', { class: 'check' }, h('input', { type: 'checkbox', 'data-k': 'enabled', checked: p.enabled !== false }), ' Active'),
      h('label', { class: 'check' }, h('input', { type: 'checkbox', 'data-k': 'tls', checked: !!p.tls }), ' TLS'),
      h('label', { class: 'field grow' }, h('span', {}, 'Empreinte TLS (facultatif)'), h('input', { 'data-k': 'fingerprint', value: p.fingerprint || '', spellcheck: 'false' }))),
    h('details', {}, h('summary', { class: 'small' }, 'Identifiant et mot de passe'),
      h('div', { class: 'row-pool' },
        h('label', { class: 'field grow' }, h('span', {}, 'Identifiant (vide = adresse.worker)'), h('input', { 'data-k': 'user', value: p.user || '', spellcheck: 'false' })),
        h('label', { class: 'field' }, h('span', {}, 'Mot de passe'), h('input', { 'data-k': 'password', value: p.password ?? 'x' })))),
    h('div', { class: 'actions' },
      h('button', { class: 'btn btn-small', type: 'button', disabled: i === 0, onclick: () => movePool(i, -1) }, '↑ Monter'),
      h('button', { class: 'btn btn-small btn-danger', type: 'button', onclick: () => removePool(i) }, 'Supprimer')));
  return row;
}

function readPools() {
  return [...$('pools').querySelectorAll('.pool-row')].map((row) => {
    const p = {};
    row.querySelectorAll('[data-k]').forEach((inp) => { p[inp.dataset.k] = inp.type === 'checkbox' ? inp.checked : inp.value.trim(); });
    p.port = Number(p.port);
    return p;
  });
}

function drawPools(pools) {
  fill($('pools'), pools.map(poolRow));
}

function movePool(i, d) {
  const pools = readPools();
  [pools[i], pools[i + d]] = [pools[i + d], pools[i]];
  drawPools(pools);
}

function removePool(i) {
  const pools = readPools();
  pools.splice(i, 1);
  drawPools(pools);
}

function renderMinerStatus(s) {
  const m = s.miner;
  const txt = m.install.busy ? 'Téléchargement et vérification en cours…'
    : m.installed ? `Installé : ${m.path}` : 'Pas encore installé.';
  fill($('miner-status'), h('span', { class: m.installed ? 'gain' : 'warn' }, txt),
    m.install.done ? h('span', { class: 'muted' }, ` · ${m.install.done.release}, SHA-256 vérifié ${m.install.done.sha256.slice(0, 16)}…`) : '',
    m.install.error ? h('span', { class: 'loss' }, ` · ${m.install.error}`) : '');
  $('btn-install').textContent = m.installed ? 'Réinstaller le mineur officiel' : 'Télécharger le mineur officiel';
  $('btn-install').disabled = m.install.busy;
}

function openSettings() {
  if (!state) return;
  const c = state.config;
  $('f-address').value = c.address;
  $('f-worker').value = c.worker;
  $('f-threads').value = c.threads;
  $('f-threads-hint').textContent = `0 = conseillé pour ce processeur (${state.advice.threads}).`;
  $('f-priority').value = c.priority;
  $('f-hugepages').checked = c.huge_pages;
  $('f-autostart').checked = c.autostart;
  $('f-minerpath').value = c.miner_path;
  $('f-watts').value = c.watts;
  $('f-kwh').value = c.kwh_price;
  $('f-price').value = c.price_eur;
  $('settings-error').textContent = '';
  drawPools(c.pools);
  renderMinerStatus(state);
  $('dlg-settings').showModal();
}

async function saveSettings(ev) {
  ev.preventDefault();
  const body = {
    address: $('f-address').value.trim(), worker: $('f-worker').value.trim(), pools: readPools(),
    threads: Number($('f-threads').value || 0), priority: Number($('f-priority').value || 0),
    huge_pages: $('f-hugepages').checked, autostart: $('f-autostart').checked, miner_path: $('f-minerpath').value.trim(),
    watts: Number($('f-watts').value || 0), kwh_price: $('f-kwh').value || '0', price_eur: $('f-price').value || '0',
  };
  try {
    const out = await api('/api/config', { method: 'PUT', body });
    $('dlg-settings').close();
    toast(out.restart_needed ? 'Enregistré. Redémarrez le mineur pour appliquer.' : 'Paramètres enregistrés.');
    if (out.restart_needed && confirm('Redémarrer le mineur maintenant pour appliquer les réglages ?')) action('/api/miner/restart');
    refresh();
  } catch (e) {
    $('settings-error').textContent = e.message;
  }
}

// ---------------- Optimisation ----------------
function openOptimize() {
  if (!state) return;
  const cpu = state.cpu;
  const a = state.advice;
  const live = state.miner.live;
  const l3 = cpu.l3 ? `${nf0.format(cpu.l3 / 1048576)} Mo` : 'inconnu';
  fill($('optimize-body'),
    h('dl', { class: 'metrics' },
      metric('Processeur', cpu.model),
      metric('Cœurs / threads', `${cpu.cores ?? '?'} / ${cpu.threads}`),
      metric('Cache L3', l3),
      metric('Système', `${cpu.platform}${cpu.wsl ? ' (WSL)' : ''}`),
      metric('Threads actuels', String(state.threads)),
      metric('Hashrate actuel', live ? fmtHr(live.hr60s ?? live.hr10s) : 'mineur arrêté')),
    h('div', { class: 'reco' },
      h('p', {}, h('strong', {}, `Réglage conseillé : ${a.threads} threads`), h('span', { class: 'muted' }, ` (${a.why}).`)),
      h('label', { class: 'field small-field' }, h('span', {}, 'Threads à appliquer'),
        h('input', { id: 'opt-threads', type: 'number', min: 1, max: cpu.threads, value: a.threads }))),
    h('ul', { class: 'tips' }, a.tips.map((t) => h('li', { class: `tip tip-${t.level}` },
      h('strong', {}, t.title), h('p', {}, t.text),
      t.command ? h('div', { class: 'cmd' }, h('code', { class: 'mono' }, t.command),
        h('button', { class: 'btn btn-small', type: 'button', onclick: (e) => { navigator.clipboard.writeText(t.command); e.target.textContent = 'Copiée ✓'; } }, 'Copier')) : ''))),
    h('p', { class: 'muted small' }, 'Astuce : comparez le hashrate 15 min avant et après un changement ; les 10 premières secondes ne sont pas représentatives.'));
  $('dlg-optimize').showModal();
}

async function applyThreads() {
  const t = Number($('opt-threads').value || 0);
  const out = await action('/api/optimize', { threads: t }, $('btn-apply-threads'));
  if (out) {
    $('dlg-optimize').close();
    if (!out.message) toast(`Réglé sur ${t} threads${state && state.miner.running ? '' : ' (appliqué au prochain démarrage)'}.`);
  }
}

// ---------------- Démarrage ----------------
document.querySelectorAll('dialog [data-close]').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()));
$('btn-start').addEventListener('click', (e) => action('/api/miner/start', {}, e.currentTarget));
$('btn-stop').addEventListener('click', (e) => action('/api/miner/stop', {}, e.currentTarget));
$('btn-settings').addEventListener('click', openSettings);
$('btn-optimize').addEventListener('click', openOptimize);
$('btn-apply-threads').addEventListener('click', applyThreads);
$('form-settings').addEventListener('submit', saveSettings);
$('pool-add').addEventListener('click', () => drawPools([...readPools(), { name: 'Pool de secours', host: '', port: 3333, tls: false, enabled: true, password: 'x' }]));
$('pool-official').addEventListener('click', () => {
  const others = readPools().filter((p) => p.host !== OFFICIAL.host);
  drawPools([
    { name: 'Pool officielle Zecnero', host: OFFICIAL.host, port: OFFICIAL.tls, tls: true, fingerprint: OFFICIAL.fingerprint, user: '', password: 'x', enabled: true },
    { name: 'Pool officielle Zecnero (sans TLS)', host: OFFICIAL.host, port: OFFICIAL.plain, tls: false, fingerprint: '', user: '', password: 'x', enabled: true },
    ...others]);
});
$('btn-install').addEventListener('click', (e) => action('/api/miner/install', {}, e.currentTarget));
$('log-box').addEventListener('toggle', renderLog);
$('btn-quit').addEventListener('click', async () => {
  if (!confirm('Arrêter le cockpit ? Le mineur continue de tourner.')) return;
  await api('/api/shutdown', { method: 'POST' }).catch(() => {});
  document.body.replaceChildren(h('main', {}, h('p', {}, 'Cockpit arrêté. Le mineur continue de miner. Relancez le cockpit pour le suivre.')));
});

renderSupport($('support-box'));
renderPeriods();
refresh();
renderHistory();
setInterval(refresh, 5000);
setInterval(renderHistory, 60000);
