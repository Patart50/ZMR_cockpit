// zmr-cockpit — page principale, au design du cockpit Multi-RX : jauges, températures, énergie, historique,
// compte pool, cœurs, console, configuration et optimisation. Sans dépendance (canvas maison).
// Licence AGPL-3.0. Créé par Arnaud (Patart50).

import { renderSupport } from './apropos.js';

const $ = (id) => document.getElementById(id);
const TOKEN = document.querySelector('meta[name="cockpit-token"]').content;
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ESC[c]);
const ok = (v) => v !== null && v !== undefined && v !== '' && Number.isFinite(Number(v));
const num = (v) => (ok(v) ? Number(v) : null);
const OFFICIAL = { host: 'stratum.zecnero.org', tls: 3334, plain: 3333,
  fingerprint: '7b9008238d300004c54c1aa4652eaeca6a75263f0bbc0fb37216f329b5fbeb19' };
const TITLE = 'ZMR Cockpit — Zecnero';

// ---------- Formats ----------
function nf(v, d = 2) { return ok(v) ? Number(v).toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—'; }
const fmtInt = (v) => (ok(v) ? Math.round(v).toLocaleString('fr-FR') : '—');
function si(v, unit = '', d = 2) {
  if (!ok(v)) return '—';
  const P = ['', 'k', 'M', 'G', 'T', 'P', 'E'];
  let n = Math.abs(v), i = 0;
  while (n >= 1000 && i < P.length - 1) { n /= 1000; i++; }
  const pre = P[i] + unit;
  return `${nf(Math.sign(v) * n, i ? d : (n < 10 && n % 1 ? 1 : 0))}${pre ? ' ' + pre : ''}`;
}
const fmtHr = (h) => si(h, 'H/s', 2);
function fmtEur(v, signed = false) {
  if (!ok(v)) return '—';
  const n = Number(v), a = Math.abs(n);
  let digits = 2;
  if (a > 0 && a < 0.01) digits = Math.min(8, 2 - Math.floor(Math.log10(a)) + 1);
  else if (a < 1) digits = 3;
  const s = n.toLocaleString('fr-FR', { minimumFractionDigits: Math.min(digits, 2), maximumFractionDigits: digits });
  return `${signed && n > 0 ? '+' : ''}${s} €`;
}
function fmtPrice(v) {
  if (!ok(v)) return '—';
  const n = Number(v);
  if (n >= 1) return `${n.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} €`;
  return `${n.toLocaleString('fr-FR', { maximumSignificantDigits: 3 })} €`;
}
function fmtCoins(v) {
  if (!ok(v)) return '—';
  const n = Number(v);
  if (n === 0) return '0';
  if (Math.abs(n) < 0.01) return n.toLocaleString('fr-FR', { maximumSignificantDigits: 3 });
  return n.toLocaleString('fr-FR', { maximumFractionDigits: Math.abs(n) >= 100 ? 1 : 4 });
}
function fmtDuration(sec) {
  if (!(sec > 0) || !Number.isFinite(sec)) return '—';
  const m = sec / 60;
  if (m < 1) return `${Math.round(sec)} s`;
  if (m < 60) return `${Math.round(m)} min`;
  const h = m / 60;
  if (h < 48) return `${Math.floor(h)} h ${String(Math.round(m % 60)).padStart(2, '0')}`;
  const d = h / 24;
  if (d < 60) return `${d.toFixed(d < 10 ? 1 : 0).replace('.', ',')} jours`;
  const y = d / 365.25;
  if (y < 2) return `${Math.round(d / 30.44)} mois`;
  return `${fmtInt(y)} ans`;
}
function fmtProb(p) {
  if (!ok(p)) return '—';
  const pct = p * 100;
  if (pct >= 99.95) return '≈ 100 %';
  if (pct >= 1) return `${pct.toFixed(1).replace('.', ',')} %`;
  if (pct >= 0.001) return `${pct.toLocaleString('fr-FR', { maximumSignificantDigits: 2 })} %`;
  if (p <= 0) return '0 %';
  return `1 sur ${fmtInt(1 / p)}`;
}
function fmtUptime(s) { if (!s) return '—'; s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60); return h > 0 ? `${h} h ${String(m).padStart(2, '0')}` : `${m} min ${s % 60} s`; }
const dmhm = (ts) => new Date(ts * 1000).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
const signCls = (v) => (!ok(v) ? '' : v >= 0 ? 'pos' : 'neg');
function ago(ts, now) {
  if (!ts) return '—';
  const s = Math.max(0, now - ts);
  return s < 90 ? `il y a ${Math.round(s)} s` : `il y a ${fmtDuration(s)}`;
}
function setText(id, t) { $(id).textContent = t; }
function setBadge(id, cls, label, pulse = false) {
  const el = $(id);
  el.className = `badge ${cls}`;
  el.innerHTML = `<span class="dot${pulse ? ' dot-pulse' : ''}"></span>${esc(label)}`;
}
let toastTimer = null;
function toast(msg, ms = 3500) {
  const t = $('toast'); t.textContent = msg; t.classList.remove('hidden');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.add('hidden'), ms);
}
async function api(path, { method = 'GET', body } = {}) {
  const opts = { method, headers: { 'X-Cockpit-Token': TOKEN }, cache: 'no-store' };
  if (method !== 'GET') { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body ?? {}); }
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}
function setRing(id, pct, color) {
  const el = $(id), c = 201, p = Math.max(0, Math.min(100, pct || 0));
  el.style.strokeDashoffset = c - (c * p) / 100;
  if (color) el.style.stroke = color;
}
function coinEur(coins, eur) {
  return { main: `${fmtCoins(coins)} ZMR`, sub: ok(eur) ? fmtEur(eur) : 'cours non renseigné' };
}
function niceScale(v) {
  const p = Math.pow(10, Math.floor(Math.log10(Math.max(1, v))));
  for (const m of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
  return 10 * p;
}

// ---------- Alerte bloc ----------
function playChime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => {
      const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + i * 0.13;
      o.type = 'triangle'; o.frequency.value = f;
      g.gain.setValueAtTime(0.18, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.45);
      o.connect(g); g.connect(ctx.destination); o.start(t); o.stop(t + 0.45);
    });
  } catch (_) { /* audio indisponible */ }
}
function showAlert(title, text) {
  setText('alert-title', title); setText('alert-text', text);
  $('alert').classList.remove('hidden');
  document.title = '🎉 BLOC — ZMR Cockpit';
}
$('alert-close').addEventListener('click', () => { $('alert').classList.add('hidden'); document.title = TITLE; });
$('btn-test').addEventListener('click', () => {
  if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission();
  playChime();
  showAlert('🎉 TEST : bloc trouvé par ton adresse', 'Simulation. Le bloc appartient à la pool (PPLNS) : ta part arrive après 100 confirmations.');
});
// Nombre de blocs trouvés mémorisé dans le navigateur : un bloc trouvé page fermée est signalé à la réouverture
const BLOCKS_KEY = 'zmr.blocksFound';
function readSeen() { try { const v = localStorage.getItem(BLOCKS_KEY); return v === null ? null : Number(v); } catch (_) { return null; } }
function writeSeen(n) { try { localStorage.setItem(BLOCKS_KEY, String(n)); } catch (_) { /* stockage indisponible */ } }
let seenBlocks = readSeen();
function handleBlocks(found) {
  if (!ok(found)) return;
  if (seenBlocks === null || found < seenBlocks) { seenBlocks = found; writeSeen(found); return; }
  if (found > seenBlocks) {
    const n = found - seenBlocks;
    seenBlocks = found; writeSeen(found);
    const txt = `${n} nouveau${n > 1 ? 'x' : ''} bloc${n > 1 ? 's' : ''} trouvé${n > 1 ? 's' : ''} par ton PC pour la pool (${found} au total). Récompense partagée en PPLNS, créditée après maturité.`;
    playChime();
    showAlert('🎉 Bloc ZMR trouvé par ton adresse', txt);
    if ('Notification' in window && Notification.permission === 'granted') new Notification('ZMR Cockpit : bloc trouvé', { body: txt });
  }
}

// ---------- Rendu ----------
let lastData = null;

function hashrateOf(s) {
  const L = s.miner.live;
  return L ? (L.hr10s || L.hr60s || 0) : 0;
}

function renderNotices(s) {
  const n = [];
  const add = (cls, html, btn, fn) => n.push({ cls, html, btn, fn });
  if (!s.config.address) add('', '<strong>1.</strong> Renseigne ton adresse de paiement <span class="mono">nu1…</span>.', '⚙ Configuration', () => openConfig('cfg-address'));
  if (!s.miner.installed && !s.miner.install.busy) add('', `<strong>${s.config.address ? '1.' : '2.'}</strong> Télécharge le mineur officiel xmrig-zecnero (empreinte SHA-256 vérifiée).`, 'Télécharger', install);
  if (s.miner.install.busy) add('info', 'Téléchargement et vérification du mineur…');
  if (s.miner.install.error) add('err', `<strong>Mineur :</strong> ${esc(s.miner.install.error)}`);
  if (s.miner.vanished && s.miner.windows) add('err', '<strong>Mineur disparu :</strong> Windows Defender l\'a probablement mis en quarantaine (faux positif courant pour les mineurs).', '🛡 Autoriser le dossier', () => openConfig());
  const L = s.miner.live;
  if (L && ok(L.hugepages_pct) && L.hugepages_pct < 100) add('', `<strong>Huge pages :</strong> ${L.hugepages_pct} % seulement, hashrate réduit.`, '⚡ Voir comment les activer', openOptimize);
  if (L && L.paused) add('info', '<strong>Pause :</strong> le mineur est lancé mais ne calcule plus.', '⟳ Reprendre', () => control('resume'));
  const box = $('notices');
  box.replaceChildren(...n.map((x) => {
    const d = document.createElement('div');
    d.className = `notice ${x.cls}`;
    d.innerHTML = `<span>${x.html}</span>`;
    if (x.btn) {
      const b = document.createElement('button');
      b.className = 'btn btn-coin'; b.type = 'button'; b.textContent = x.btn;
      b.addEventListener('click', x.fn);
      d.append(b);
    }
    return d;
  }));
}

function render(s) {
  lastData = s;
  const M = s.miner, L = M.live, S = s.system, G = s.gains, H = G.hashrate, P = s.pool, st = P.stats, A = P.account;
  const E = s.economics;
  setText('clock', new Date(s.now * 1000).toLocaleTimeString('fr-FR'));
  setText('version-badge', `v${s.version || '?'}`);
  setText('mode-badge', P.official ? 'Pool officielle' : 'Pool personnalisée');
  renderNotices(s);

  // Badges
  if (M.running && L && L.paused) setBadge('miner-badge', 'badge-amber', 'mineur en pause');
  else if (M.running) setBadge('miner-badge', 'badge-emerald', L ? 'mineur actif' : 'mineur : démarrage…', true);
  else setBadge('miner-badge', 'badge-red', M.installed ? 'mineur arrêté' : 'mineur non installé');
  if (L && L.pool) setBadge('conn-badge', L.failures ? 'badge-amber' : 'badge-emerald', `${L.tls ? 'TLS · ' : ''}${L.pool.split(':')[0]}`);
  else setBadge('conn-badge', 'badge-muted', 'pool non connectée');
  setBadge('api-badge', L ? 'badge-emerald' : (M.running ? 'badge-amber' : 'badge-muted'), L ? 'API XMRig R/W' : 'API XMRig off');
  setBadge('poolapi-badge', st && !P.stats_error ? 'badge-emerald' : (P.stats_error ? 'badge-red' : 'badge-muted'),
    st && !P.stats_error ? 'pool.zecnero.org' : 'pool.zecnero.org injoignable');

  // Jauge hashrate
  const hr = hashrateOf(s);
  const peak = Math.max(H.peak_24h || 0, L && L.hr_max ? L.hr_max : 0);
  const scale = niceScale(Math.max(100, peak * 1.1, hr * 1.1));
  $('hr-arc').style.strokeDashoffset = 251.3 * (1 - Math.min(1, hr / scale));
  const peakFrac = Math.min(1, peak / scale), ang = Math.PI * (1 - peakFrac);
  const mk = $('hr-peak-mark');
  mk.setAttribute('cx', 100 + 80 * Math.cos(ang)); mk.setAttribute('cy', 100 - 80 * Math.sin(ang));
  mk.setAttribute('opacity', peak > 0 ? 0.9 : 0);
  const big = hr >= 1000 ? { v: nf(hr / 1000, 2), u: 'kH/s' } : { v: nf(hr, 1), u: 'H/s' };
  setText('hr-big', big.v); setText('hr-unit', big.u);
  setText('hr-avg', fmtHr(H.avg_1h)); setText('hr-peak', fmtHr(peak || null));
  setText('threads-tag', `${L && L.threads ? L.threads : s.threads}/${s.cpu.threads} threads`);
  setText('hr-sub', `Moy. 24 h ${fmtHr(H.avg_24h)} · record ${fmtHr(H.record)} · échelle 0–${fmtHr(scale)}`);
  const hist = H.spark || [], hmax = Math.max(1, ...hist.map((x) => x.hr || 0));
  $('spark').innerHTML = hist.map((x) => `<i style="height:${Math.max(4, Math.round(((x.hr || 0) / hmax) * 100))}%" title="${esc(new Date(x.t * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }))} · ${fmtHr(x.hr)}"></i>`).join('');

  // Système
  const t = S.temp;
  setText('val-temp', t ? `${Math.round(t)}°` : 'N/A');
  $('val-temp').parentElement.title = t ? 'Température max du processeur' : 'Capteur non lisible ici (WSL, machine virtuelle ou Windows sans psutil)';
  setRing('ring-temp', t ? (t / 100) * 100 : 0, !t ? '#64748b' : t < 70 ? '#10b981' : t <= 85 ? '#f7931a' : '#ef4444');
  setText('val-cpu', ok(S.cpu) ? `${Math.round(S.cpu)}%` : '—'); setRing('ring-cpu', S.cpu);
  setText('val-ram', ok(S.ram) ? `${Math.round(S.ram)}%` : '—'); setRing('ring-ram', S.ram, S.ram > 90 ? '#ef4444' : '#a855f7');
  setText('pwr-big', `${nf(S.watts, 0)} W`); setText('pwr-max', `/ ${nf(S.max_watts, 0)} W max`);
  $('pwr-bar').style.width = `${S.max_watts ? Math.min(100, (S.watts / S.max_watts) * 100) : 0}%`;
  if (L && ok(L.hugepages_pct)) {
    $('hp-badge').className = `badge ${L.hugepages_pct >= 100 ? 'badge-emerald' : 'badge-amber'}`;
    setText('hp-badge', `HugePages ${L.hugepages_pct} %`);
  } else if (ok(S.hp_total)) {
    $('hp-badge').className = `badge ${S.hp_total >= S.hp_needed ? 'badge-emerald' : 'badge-amber'}`;
    setText('hp-badge', `HugePages ${S.hp_total}/${S.hp_needed}`);
  } else { $('hp-badge').className = 'badge badge-muted'; setText('hp-badge', 'HugePages —'); }
  setText('uptime', fmtUptime(L && L.uptime)); setText('ping', L && L.ping ? `${Math.round(L.ping)} ms` : '—');

  // Chance de bloc (ton hashrate face à la difficulté réseau)
  const netDiff = st && st.net_difficulty, netHr = st && st.net_hashrate;
  const rate = hr > 0 && netDiff ? hr / netDiff : 0;      // blocs par seconde trouvés par ton PC
  const pIn = (sec) => 1 - Math.exp(-rate * sec);
  setText('p24', rate > 0 ? fmtProb(pIn(86400)) : '—');
  setText('share-badge', hr > 0 && netHr ? `${((hr / netHr) * 100).toLocaleString('fr-FR', { maximumSignificantDigits: 3 })} % du réseau` : 'réseau inconnu');
  setText('exp-block', rate > 0 ? `1 bloc / ${fmtDuration(1 / rate)}` : '—');
  setText('p30', rate > 0 ? `${fmtProb(pIn(7 * 86400))} · ${fmtProb(pIn(30 * 86400))}` : '—');
  const best = L && L.best && L.best.length ? Math.max(...L.best) : 0;
  setText('best-diff', best ? si(best) : '—');
  setText('shares-cnt', L ? `${fmtInt(L.accepted)} / ${fmtInt(L.rejected)}` : '—');
  const bestPct = best && netDiff ? (best / netDiff) * 100 : 0;
  setText('diff-pct', netDiff ? `${bestPct.toLocaleString('fr-FR', { maximumSignificantDigits: 3 })} %` : 'cible inconnue');
  $('diff-prog').style.width = `${Math.min(100, Math.max(bestPct > 0 ? 1 : 0, bestPct))}%`;

  // Gains
  const price = num(s.config.price_eur) || 0, kwhPrice = num(s.config.kwh_price) || 0;
  const zmrDay = num(E.zmr_day), eurDay = num(E.eur_day);
  setText('price-badge', price > 0 ? `1 ZMR = ${fmtPrice(price)}` : 'cours non renseigné');
  const td = coinEur(G.today.coins, G.today.eur);
  setText('g-today', td.main); setText('g-today-sub', `${td.sub} · ${nf(G.today.hours, 1)} h de minage`);
  const tt = coinEur(G.total.coins, G.total.eur);
  setText('g-total', tt.main); setText('g-total-sub', tt.sub);
  setText('g-day', zmrDay > 0 ? `${fmtCoins(zmrDay)} ZMR` : '—');
  setText('g-day-sub', zmrDay > 0 ? (ok(eurDay) ? fmtEur(eurDay) : 'cours inconnu') : (hr > 0 ? 'stats pool indisponibles' : 'mineur arrêté'));
  const bf = A ? A.blocks_found || 0 : null;
  setText('g-blocks', ok(bf) ? String(bf) : '—'); $('g-blocks').style.color = bf ? 'var(--emerald)' : '';
  setText('g-blocks-sub', st && st.pool_blocks ? `par ton adresse · ${fmtInt(st.pool_blocks)} pour la pool` : 'par ton adresse');
  if (A) {
    setText('g-real', `${fmtCoins(A.balance)} ZMR`);
    setText('g-real-sub', `disponible${num(A.immature) > 0 ? ` · immature ${fmtCoins(A.immature)}` : ''} · payé ${fmtCoins(A.paid)}`);
  } else {
    setText('g-real', '—');
    setText('g-real-sub', !s.config.address ? 'adresse non renseignée (⚙ Configuration)' : !P.official ? 'pool personnalisée' : (P.account_error || 'lecture du compte…'));
  }
  handleBlocks(bf);
  renderPool(s);

  // Ruban
  setText('rib-pool', L && L.pool ? `${L.pool}${L.tls ? ' (TLS)' : ''}` : (s.config.pools.find((p) => p.enabled) || {}).host || '—');
  setText('rib-pooldiff', L && L.diff ? si(L.diff) : '—');
  setText('rib-height', st && st.height ? `#${fmtInt(st.height)}` : '#—');
  setText('rib-target', netDiff ? si(netDiff) : '—');
  setText('rib-nethr', netHr ? fmtHr(netHr) : '—');
  setText('rib-reward', st && st.reward ? `${fmtCoins(st.reward)} ZMR${st.fee ? ` (−${nf(st.fee, 1)} % pool, −3 % fondateur)` : ''}` : 'inconnue');
  setText('rib-miners', st && ok(st.pool_miners) ? fmtInt(st.pool_miners) : '—');
  $('rib-official').classList.toggle('hidden', !st);
  if (st) {
    setText('rib-official-txt', `pool ${fmtHr(st.pool_hashrate)}${ok(st.pool_share) ? ` · ${nf(st.pool_share * 100, 1)} % du réseau` : ''}`
      + ` · ${fmtInt(st.pool_workers)} workers · ${st.payout_scheme || 'PPLNS'} · paiement dès ${fmtCoins(st.min_payment)} ZMR`
      + ` · ${st.maturity || 100} confirmations · bloc toutes les ${st.block_time || 75} s`
      + (st.last_block ? ` · dernier bloc pool ${ago(st.last_block, s.now)}` : ''));
  }

  // Énergie & rentabilité
  const watts = S.watts || 0, costDay = (watts * 24 / 1000) * kwhPrice;
  setText('e-w', `${nf(watts, 0)} W`);
  setText('e-w-sub', M.running ? `${nf(watts * 24 / 1000, 2)} kWh/j` : 'mineur arrêté');
  setText('e-cost-day', fmtEur(costDay));
  setText('e-cost-day-sub', `${fmtEur(costDay * 30.44)}/mois à ${fmtPrice(kwhPrice)}/kWh`);
  setText('e-rev-day', ok(eurDay) ? fmtEur(eurDay) : (zmrDay > 0 ? `${fmtCoins(zmrDay)} ZMR` : '—'));
  setText('e-rev-day-sub', zmrDay > 0 ? `${fmtCoins(zmrDay)} ZMR/j espérés` : 'hashrate ou stats pool manquants');
  const profitDay = ok(eurDay) ? eurDay - costDay : null;
  setText('e-profit-day', ok(profitDay) ? fmtEur(profitDay, true) : '—');
  $('e-profit-day').className = `metric-big mono ${signCls(profitDay)}`;
  setText('e-profit-day-sub', ok(profitDay) ? 'revenu − électricité' : 'renseigne le cours');
  if (zmrDay > 0 && costDay > 0) {
    const be = costDay / zmrDay;
    setText('e-break', `1 ZMR > ${fmtPrice(be)}`);
    $('e-break').className = `metric-big mono ${price > 0 ? (price >= be ? 'pos' : 'neg') : ''}`;
    setText('e-break-sub', price > 0 ? `cours saisi : ${fmtPrice(price)}` : 'renseigne le cours pour comparer');
  } else { setText('e-break', '—'); $('e-break').className = 'metric-big mono'; setText('e-break-sub', costDay > 0 ? 'gains espérés inconnus' : 'renseigne le prix du kWh'); }
  setText('e-today', fmtEur(G.today.cost));
  setText('e-today-sub', `${nf(G.today.kwh, 3)} kWh depuis minuit`);
  setText('e-cost-total', fmtEur(G.total.cost));
  setText('e-cost-total-sub', `${nf(G.total.kwh, 2)} kWh`);
  setText('e-gain-total', ok(G.total.eur) ? fmtEur(G.total.eur) : `${fmtCoins(G.total.coins)} ZMR`);
  setText('e-gain-total-sub', `${fmtCoins(G.total.coins)} ZMR espérés`);
  setText('e-profit-total', ok(G.total.profit) ? fmtEur(G.total.profit, true) : '—');
  $('e-profit-total').className = `metric-big mono ${signCls(G.total.profit)}`;
  setText('e-hours', `${nf(G.total.hours, 1)} h`);
  setText('e-hours-sub', G.total.since ? `depuis le ${new Date(G.total.since * 1000).toLocaleDateString('fr-FR')}` : 'aucune donnée');
  setText('eco-since', `ZMR · ${s.cpu.model}`);

  // Diffs de la session (XMRig garde les 10 meilleures)
  setText('diffs-target', netDiff ? `cible ${si(netDiff)}` : 'cible —');
  const diffs = (L && L.best ? L.best : []).filter((d) => d > 0).sort((a, b) => b - a);
  $('tb-diffs').innerHTML = diffs.map((d, i) => {
    const pct = netDiff ? (d / netDiff) * 100 : null;
    return `<tr><td><span style="color:var(--text-dim)">#${i + 1}</span></td>
      <td class="mono" style="color:var(--emerald);font-weight:700">${si(d)}${i === 0 ? ' <span class="badge badge-coin" style="padding:0 6px">record</span>' : ''}</td>
      <td class="mono">${ok(pct) ? `${pct.toLocaleString('fr-FR', { maximumSignificantDigits: 3 })} %<div class="mini-bar"><i style="width:${Math.min(100, Math.max(2, pct))}%"></i></div>` : '—'}</td></tr>`;
  }).join('') || '<tr><td class="empty" colspan="3">En attente des premières shares…</td></tr>';

  // Paiements
  const pays = A ? A.payments || [] : [];
  setText('pay-count', String(pays.length));
  $('tb-pay').innerHTML = pays.map((p) => `<tr>
      <td>${p.time ? dmhm(p.time) : '—'}<small class="mono" title="${esc(p.txid)}">${esc((p.txid || '').slice(0, 12))}${p.txid ? '…' : ''}</small></td>
      <td class="mono" style="color:var(--coin);font-weight:700">${fmtCoins(p.amount)} ZMR${price ? `<small>${fmtEur(num(p.amount) * price)}</small>` : ''}</td>
      <td>${/confirm/i.test(p.status) ? '<span class="badge badge-emerald">confirmé</span>' : `<span class="badge badge-muted">${esc(p.status || '—')}</span>`}</td></tr>`).join('')
    || `<tr><td class="empty" colspan="3">Aucun paiement pour l'instant. La pool paie dès ${st && st.min_payment ? fmtCoins(st.min_payment) : '0,5'} ZMR disponibles.</td></tr>`;

  // Cœurs
  const pc = S.cores || [];
  setText('cores-sub', pc.length ? `${pc.length} threads logiques · moyenne ${Math.round(S.cpu || 0)} %` : 'charge par cœur indisponible sur ce système');
  $('cores-grid').innerHTML = pc.map((p, i) => `<div class="core-box${p > 60 ? ' on' : ''}"><div style="display:flex;justify-content:space-between;font-size:0.64rem"><span style="color:var(--text-dim)">C${i}</span><strong class="mono">${Math.round(p)}%</strong></div><div class="bar-track" style="height:5px;margin:4px 0 0"><div class="bar-fill${p > 60 ? ' coin' : ''}" style="width:${p}%"></div></div></div>`).join('');

  if (isOpen('config-modal')) renderMinerStatus(s);
}

function renderPool(s) {
  const P = s.pool, A = P.account, st = P.stats, price = num(s.config.price_eur) || 0;
  setText('pool-src', P.official ? `pool.zecnero.org/api/miner · ${P.account_ts ? `lu ${ago(P.account_ts, s.now)}` : 'rafraîchi chaque minute'}` : 'pool personnalisée');
  const blank = (msg, color) => {
    ['pl-due', 'pl-paid', 'pl-hr', 'pl-hr-long', 'pl-workers'].forEach((id) => setText(id, '—'));
    ['pl-due-sub', 'pl-paid-sub', 'pl-hr-sub', 'pl-long-sub', 'pl-shares'].forEach((id) => setText(id, ''));
    $('tb-workers').innerHTML = `<tr><td class="empty" colspan="6" style="color:${color || 'var(--text-dim)'}">${msg}</td></tr>`;
    setText('pool-note', '');
  };
  if (!P.official) return blank('Les statistiques de compte ne sont lues que pour la pool officielle. Consulte le site de ta pool.');
  if (!s.config.address) return blank('Renseigne ton adresse nu1… dans ⚙ Configuration pour voir ton compte.');
  if (!A) return blank(P.account_error ? `✕ Pool injoignable : ${esc(P.account_error)}` : 'Lecture du compte…', P.account_error ? '#fca5a5' : null);
  setText('pl-due', `${fmtCoins(A.balance)} ZMR`);
  setText('pl-due-sub', `disponible${price ? ` · ${fmtEur(num(A.balance) * price)}` : ''}${st && st.min_payment ? ` · paiement dès ${fmtCoins(st.min_payment)} ZMR` : ''}`);
  setText('pl-paid', `${fmtCoins(A.paid)} ZMR`);
  const np = (A.payments || []).length;
  setText('pl-paid-sub', `${np} paiement${np > 1 ? 's' : ''} récent${np > 1 ? 's' : ''}${price ? ` · ${fmtEur(num(A.paid) * price)}` : ''}`);
  setText('pl-hr', `${fmtHr(A.hashrate)} · ${fmtHr(A.hashrate_1h)}`);
  const mine = A.workers.find((w) => w.name === P.worker);
  const local = hashrateOf(s);
  if (mine && local > 0 && mine.hashrate > 0) {
    const gap = (mine.hashrate / local - 1) * 100;
    setText('pl-hr-sub', `ton PC : pool ${fmtHr(mine.hashrate)} vs XMRig ${fmtHr(local)} (${gap > 0 ? '+' : ''}${nf(gap, 0)} %)`);
  } else setText('pl-hr-sub', mine ? `ton PC (${mine.name}) : ${fmtHr(mine.hashrate)}` : 'worker de ce PC pas encore vu');
  setText('pl-hr-long', `${fmtCoins(A.immature)} · ${fmtCoins((num(A.in_flight) || 0) + (num(A.confirming) || 0))}`);
  setText('pl-long-sub', `${A.blocks_found || 0} bloc${A.blocks_found > 1 ? 's' : ''} trouvé${A.blocks_found > 1 ? 's' : ''} par toi${st && st.payout_scheme ? ` · ${st.payout_scheme}` : ''}`);
  const online = A.workers.filter((w) => w.last_share && s.now - w.last_share < 600);
  setText('pl-workers', `${online.length} / ${A.workers.length}`);
  setText('pl-shares', `${fmtInt(A.workers.reduce((a, w) => a + (w.shares_1h || 0), 0))} shares en 1 h`);
  $('tb-workers').innerHTML = A.workers.map((w) => {
    const on = w.last_share && s.now - w.last_share < 600;
    return `<tr>
      <td style="font-weight:800">${esc(w.name || '(sans nom)')}${w.name === P.worker ? ' <span class="badge badge-coin">ce PC</span>' : ''}</td>
      <td>${on ? '<span class="badge badge-emerald"><span class="dot dot-pulse"></span>en ligne</span>' : '<span class="badge badge-muted">hors ligne</span>'}</td>
      <td class="mono" style="color:var(--emerald);font-weight:700">${fmtHr(w.hashrate)}</td>
      <td class="mono">${fmtHr(w.hashrate_1h)}</td>
      <td>${ago(w.last_share, s.now)}</td>
      <td class="mono">${ok(w.shares_1h) ? fmtInt(w.shares_1h) : '—'}</td></tr>`;
  }).join('') || '<tr><td class="empty" colspan="6">Aucun worker vu par la pool pour cette adresse (quelques minutes après le démarrage).</td></tr>';
  const others = A.workers.filter((w) => w.name !== P.worker).map((w) => w.name);
  setText('pool-note', `Compte : ${s.config.address}. ${others.length ? `Autres workers sur ce compte : ${others.join(', ')}. ` : ''}`
    + 'Montants en zatoshis convertis (1 ZMR = 10⁸). Disponible = payable ; immature = part de blocs pas encore mûrs (100 confirmations).'
    + `${P.account_error ? ` Dernière erreur : ${P.account_error}.` : ''}`);
}

async function renderLog() {
  try {
    const d = await api('/api/log');
    const lb = $('log-box'), atBottom = lb.scrollHeight - lb.scrollTop - lb.clientHeight < 30;
    lb.innerHTML = (d.lines || []).map((l) => {
      const cls = /accepted|block found|BLOCK|\bOK\b/i.test(l) ? 'log-ok' : (/error|fail|reject|invalid/i.test(l) ? 'log-err' : (/new job|net |pool/i.test(l) ? 'log-net' : ''));
      return `<div class="${cls}">${esc(l)}</div>`;
    }).join('') || '<div style="color:var(--text-dim)">Journal vide : le mineur n\'a pas encore tourné.</div>';
    if (atBottom) lb.scrollTop = lb.scrollHeight;
    setText('logs-sub', 'logs/miner.log');
  } catch (_) { /* prochain tour */ }
}

async function fetchState() {
  try { render(await api('/api/state')); }
  catch (e) { setBadge('api-badge', 'badge-red', 'cockpit hors ligne'); console.error(e); }
}

// ---------- Graphiques (canvas, sans dépendance) ----------
const charts = {
  'ch-hr': {
    tip: 'tip-hr', pts: [],
    left: { keys: ['hs_max', 'hs'], fmt: (v) => fmtHr(v), zero: true },
    right: { keys: ['temp'], fmt: (v) => `${nf(v, 0)} °C` },
    series: [
      { type: 'bar', key: 'hs_max', color: 'rgba(16,185,129,0.22)' },
      { type: 'bar', key: 'hs', color: 'rgba(16,185,129,0.85)' },
      { type: 'line', key: 'temp', axis: 'r', color: '#f7931a', width: 1.6 },
    ],
    tipHtml: (p) => `<b>${dmhm(p.t)}</b><br>Hashrate moy. <b style="color:#10b981">${fmtHr(p.hs)}</b> · pic ${fmtHr(p.hs_max)}`
      + (ok(p.pool_hr) ? `<br>Vu par la pool ${fmtHr(p.pool_hr)}` : '')
      + `<br>Temps de minage ${ok(p.cover) ? nf(p.cover * 100, 0) + ' %' : '—'}`
      + `<br>CPU ${ok(p.cpu) ? nf(p.cpu, 0) + ' %' : '—'} · ${ok(p.watts) ? nf(p.watts, 0) + ' W' : '—'}`
      + `<br>Température max <b style="color:#f7931a">${ok(p.temp) ? nf(p.temp, 0) + ' °C' : 'N/A'}</b>`,
  },
  'ch-gain': {
    tip: 'tip-gain', pts: [],
    left: { keys: ['g'], fmt: (v) => gainAxis(v), zero: true },
    right: { keys: ['cum'], fmt: (v) => gainAxis(v), zero: true },
    series: [
      { type: 'bar', key: 'g', color: 'coin' },
      { type: 'line', key: 'cum', axis: 'r', color: '#00d2ff', width: 2.2, fill: 'rgba(0,210,255,0.10)' },
    ],
    tipHtml: (p) => `<b>${dmhm(p.t)}</b><br>Gains <b style="color:var(--coin)">${gainFmt(p.g)}</b>`
      + (gainMode === 'eur' ? `<br>${fmtCoins(p.coins)} ZMR` : '')
      + `<br>Cumul <b style="color:#00d2ff">${gainFmt(p.cum)}</b>`
      + (gainMode === 'eur' ? `<br>Élec. cumulée <b style="color:#ef4444">${fmtEur(p.cumCost)}</b>` : `<br>Élec. intervalle ${fmtEur(p.cost)}`),
  },
};
let bucket = 900, gainMode = 'coins';
function gainFmt(v) { return gainMode === 'eur' ? fmtEur(v) : `${fmtCoins(v)} ZMR`; }
function gainAxis(v) {
  if (!ok(v)) return '—';
  const s = v === 0 ? '0' : Number(v).toLocaleString('fr-FR', { maximumSignificantDigits: 3 });
  return gainMode === 'eur' ? `${s} €` : s;
}
function axisRange(pts, keys, zero) {
  let lo = Infinity, hi = -Infinity;
  pts.forEach((p) => keys.forEach((k) => { const v = p[k]; if (ok(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }));
  if (lo === Infinity) return null;
  if (zero) lo = 0;
  if (hi === lo) { hi = hi === 0 ? 1 : hi * 1.05; lo = zero ? 0 : lo * 0.95; }
  const pad = (hi - lo) * 0.08;
  return [zero ? 0 : Math.max(0, lo - pad), hi + pad];
}
function drawChart(id) {
  const ch = charts[id], c = $(id), pts = ch.pts;
  const box = c.parentElement.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  c.width = Math.round(box.width * dpr); c.height = Math.round(box.height * dpr);
  const ctx = c.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const w = box.width, h = box.height, pl = 76, pr = 76, pt = 14, pb = 24;
  const cw = w - pl - pr, chh = h - pt - pb;
  ctx.clearRect(0, 0, w, h);
  ctx.font = '10px ui-monospace, monospace';
  const L = axisRange(pts, ch.left.keys, ch.left.zero), R = axisRange(pts, ch.right.keys, ch.right.zero);
  if (!pts.length || !L) {
    ctx.fillStyle = '#64748b';
    ctx.fillText('En attente de données sur cette période… (l\'historique se remplit pendant que le mineur tourne)', pl, h / 2);
    $(ch.tip).classList.add('hidden');
    return;
  }
  const coinColor = getComputedStyle(document.documentElement).getPropertyValue('--coin').trim() || '#f4b728';
  const n = pts.length, step = cw / n, xAt = (i) => pl + (i + 0.5) * step;
  const yL = (v) => pt + chh - ((v - L[0]) / (L[1] - L[0])) * chh;
  const yR = R ? (v) => pt + chh - ((v - R[0]) / (R[1] - R[0])) * chh : null;
  ctx.strokeStyle = 'rgba(30,41,59,0.8)'; ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = pt + (chh * i) / 4;
    ctx.beginPath(); ctx.moveTo(pl, y); ctx.lineTo(w - pr, y); ctx.stroke();
    ctx.fillStyle = '#94a3b8';
    ctx.textAlign = 'right';
    ctx.fillText(ch.left.fmt(L[1] - ((L[1] - L[0]) * i) / 4), pl - 6, y + 3);
    if (R) { ctx.textAlign = 'left'; ctx.fillText(ch.right.fmt(R[1] - ((R[1] - R[0]) * i) / 4), w - pr + 6, y + 3); }
  }
  ctx.textAlign = 'center'; ctx.fillStyle = '#64748b';
  const ticks = Math.min(7, n);
  for (let k = 0; k < ticks; k++) {
    const i = Math.round((k * (n - 1)) / Math.max(1, ticks - 1));
    const dt = new Date(pts[i].t * 1000);
    const lab = bucket >= 3600
      ? dt.toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit' })
      : dt.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
    ctx.fillText(lab, xAt(i), h - 7);
  }
  ctx.textAlign = 'left';
  ch.series.forEach((s) => {
    if (s.axis === 'r' && !R) return;
    const y = s.axis === 'r' ? yR : yL;
    const color = s.color === 'coin' ? coinColor : s.color;
    if (s.type === 'bar') {
      const bw = Math.max(1, step - 2);
      pts.forEach((p, i) => {
        if (!ok(p[s.key]) || p[s.key] <= 0) return;
        const top = y(p[s.key]);
        if (s.color === 'coin') {
          const g = ctx.createLinearGradient(0, top, 0, pt + chh);
          g.addColorStop(0, color); g.addColorStop(1, 'rgba(15,23,42,0.4)');
          ctx.fillStyle = g;
        } else ctx.fillStyle = color;
        ctx.fillRect(xAt(i) - bw / 2, top, bw, pt + chh - top);
      });
    } else {
      const path = [];
      pts.forEach((p, i) => { if (ok(p[s.key])) path.push([xAt(i), y(p[s.key])]); else path.push(null); });
      if (s.fill) {
        const segs = path.filter(Boolean);
        if (segs.length > 1) {
          ctx.fillStyle = s.fill; ctx.beginPath();
          ctx.moveTo(segs[0][0], pt + chh); segs.forEach(([x, yy]) => ctx.lineTo(x, yy));
          ctx.lineTo(segs[segs.length - 1][0], pt + chh); ctx.closePath(); ctx.fill();
        }
      }
      ctx.strokeStyle = color; ctx.lineWidth = s.width || 2; ctx.setLineDash(s.dash || []);
      ctx.beginPath();
      let pen = false;
      path.forEach((q) => { if (!q) { pen = false; return; } if (pen) ctx.lineTo(q[0], q[1]); else ctx.moveTo(q[0], q[1]); pen = true; });
      ctx.stroke(); ctx.setLineDash([]);
    }
  });
  const tip = $(ch.tip);
  const i = ch.hover == null ? -1 : Math.floor((ch.hover - pl) / step);
  if (i >= 0 && i < n) {
    ctx.strokeStyle = 'rgba(248,250,252,0.35)'; ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(xAt(i), pt); ctx.lineTo(xAt(i), pt + chh); ctx.stroke(); ctx.setLineDash([]);
    tip.innerHTML = ch.tipHtml(pts[i]);
    tip.classList.remove('hidden');
    const left = xAt(i) + 12 + tip.offsetWidth > w ? xAt(i) - 12 - tip.offsetWidth : xAt(i) + 12;
    tip.style.left = `${left}px`; tip.style.top = '10px';
  } else tip.classList.add('hidden');
}
Object.keys(charts).forEach((id) => {
  const c = $(id);
  c.addEventListener('mousemove', (e) => { charts[id].hover = e.clientX - c.getBoundingClientRect().left; drawChart(id); });
  c.addEventListener('mouseleave', () => { charts[id].hover = null; drawChart(id); });
});
const drawAll = () => Object.keys(charts).forEach(drawChart);
let resizeTimer = null;
window.addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(drawAll, 150); });

let period = (() => { try { return localStorage.getItem('zmr.period') || '24h'; } catch (_) { return '24h'; } })();
function syncPeriod() { document.querySelectorAll('#period-seg .seg-btn').forEach((x) => x.classList.toggle('active', x.dataset.p === period)); }
async function loadHistory() {
  try {
    const h = await api(`/api/history?period=${period}`);
    bucket = h.bucket;
    const pts = h.points;
    const withGain = pts.filter((p) => p.coins > 0);
    gainMode = withGain.length && withGain.every((p) => ok(p.eur)) ? 'eur' : 'coins';
    let cum = 0, cumCost = 0;
    pts.forEach((p) => {
      p.g = gainMode === 'eur' ? (p.eur || 0) : (p.coins || 0);
      cum += p.g || 0; cumCost += p.cost || 0;
      p.cum = cum; p.cumCost = gainMode === 'eur' ? cumCost : null;
    });
    charts['ch-hr'].pts = pts;
    charts['ch-gain'].pts = pts;
    setText('gain-chart-total', withGain.length ? `· ${gainFmt(cum)} sur la période${gainMode === 'eur' ? ` · élec. ${fmtEur(cumCost)} · bilan ${fmtEur(cum - cumCost, true)}` : ''}` : '');
    drawAll();
  } catch (_) { /* réessai au prochain tour */ }
}
$('period-seg').addEventListener('click', (e) => {
  const b = e.target.closest('.seg-btn'); if (!b) return;
  period = b.dataset.p;
  try { localStorage.setItem('zmr.period', period); } catch (_) { /* stockage indisponible */ }
  syncPeriod(); loadHistory();
});

async function loadDaily() {
  try {
    const d = await api('/api/daily?days=60');
    setText('daily-count', `${d.rows.length} jour${d.rows.length > 1 ? 's' : ''} · 60 j`);
    $('tb-daily').innerHTML = d.rows.map((r) => `<tr>
      <td>${new Date(r.day + 'T12:00:00').toLocaleDateString('fr-FR', { weekday: 'short', day: '2-digit', month: '2-digit' })}</td>
      <td class="mono">${nf(r.hours, 1)} h</td>
      <td class="mono">${fmtHr(r.hs_avg)}</td>
      <td class="mono" style="color:var(--coin)">${fmtCoins(r.coins)}<small>${ok(r.eur) ? fmtEur(r.eur) : 'cours ?'}</small></td>
      <td class="mono" style="color:var(--amber)">${fmtEur(r.cost)}<small>${nf(r.kwh, 2)} kWh</small></td>
      <td class="mono ${signCls(r.profit)}" style="font-weight:800">${ok(r.profit) ? fmtEur(r.profit, true) : '—'}</td></tr>`).join('')
      || '<tr><td class="empty" colspan="6">Aucune journée enregistrée : les lignes apparaissent dès que le mineur tourne.</td></tr>';
  } catch (_) { /* réessai */ }
}

// ---------- Fenêtres ----------
function isOpen(id) { return !$(id).classList.contains('hidden'); }
function closeModal(id) { $(id).classList.add('hidden'); }
document.querySelectorAll('.modal-backdrop').forEach((m) => {
  m.addEventListener('click', (e) => { if (e.target === m) closeModal(m.id); });
  m.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => closeModal(m.id)));
});

// ---------- Configuration ----------
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) n.append(c instanceof Node ? c : String(c));
  return n;
}
function field(label, input, cls = '') {
  return el('div', { class: `field ${cls}` }, el('label', {}, el('span', {}, label)), input);
}
function poolRow(p, i, count) {
  const inp = (k, extra = {}) => el('input', { class: 'input-dark', 'data-k': k, value: p[k] ?? '', spellcheck: 'false', autocomplete: 'off', ...extra });
  const chk = (k, label, on) => el('label', { class: 'check' }, el('input', { type: 'checkbox', 'data-k': k, checked: on }), label);
  return el('div', { class: 'pool-row' },
    el('div', { class: 'pool-row-head' },
      el('span', {}, `Pool ${i + 1}${i === 0 ? ' · principale' : ' · secours'}`),
      el('span', { class: 'controls' },
        el('button', { class: 'btn btn-sm', type: 'button', disabled: i === 0, onclick: () => movePool(i, -1) }, '↑ Monter'),
        el('button', { class: 'btn btn-sm btn-red', type: 'button', disabled: count === 1, onclick: () => removePool(i) }, 'Supprimer'))),
    el('div', { class: 'pool-grid' },
      field('Nom', inp('name')), field('Hôte', inp('host')), field('Port', inp('port', { type: 'number', min: 1, max: 65535 }))),
    el('div', { class: 'pool-grid b' },
      chk('enabled', 'Active', p.enabled !== false), chk('tls', 'TLS', !!p.tls),
      field('Empreinte TLS (facultatif)', inp('fingerprint'))),
    el('div', { class: 'pool-grid c' },
      field('Identifiant (vide = adresse.worker)', inp('user')), field('Mot de passe', inp('password', { value: p.password ?? 'x' }))));
}
function readPools() {
  return [...$('cfg-pools').querySelectorAll('.pool-row')].map((row) => {
    const p = {};
    row.querySelectorAll('[data-k]').forEach((x) => { p[x.dataset.k] = x.type === 'checkbox' ? x.checked : x.value.trim(); });
    p.port = Number(p.port);
    return p;
  });
}
function drawPools(pools) { $('cfg-pools').replaceChildren(...pools.map((p, i) => poolRow(p, i, pools.length))); }
function movePool(i, d) { const p = readPools(); [p[i], p[i + d]] = [p[i + d], p[i]]; drawPools(p); }
function removePool(i) { const p = readPools(); p.splice(i, 1); drawPools(p); }
$('pool-add').addEventListener('click', () => drawPools([...readPools(), { name: 'Pool de secours', host: '', port: 3333, tls: false, enabled: true, password: 'x' }]));
$('pool-official').addEventListener('click', () => {
  const others = readPools().filter((p) => p.host !== OFFICIAL.host);
  drawPools([
    { name: 'Pool officielle Zecnero', host: OFFICIAL.host, port: OFFICIAL.tls, tls: true, fingerprint: OFFICIAL.fingerprint, user: '', password: 'x', enabled: true },
    { name: 'Pool officielle Zecnero (sans TLS)', host: OFFICIAL.host, port: OFFICIAL.plain, tls: false, fingerprint: '', user: '', password: 'x', enabled: true },
    ...others].slice(0, 5));
});

function updateThreadsLabel() {
  const s = $('cfg-threads'), v = Number(s.value);
  setText('lbl-threads', v === 0 ? `auto (${lastData ? lastData.advice.threads : '?'}) / ${s.max}` : `${v} / ${s.max}`);
}
$('cfg-threads').addEventListener('input', updateThreadsLabel);

function renderMinerStatus(s) {
  const m = s.miner;
  setText('cfg-miner-status', m.install.busy ? 'Téléchargement et vérification en cours…'
    : (m.installed ? `Installé : ${m.path}` : 'Pas encore installé.')
      + (m.install.done ? ` · ${m.install.done.release}, SHA-256 vérifié ${m.install.done.sha256.slice(0, 16)}…` : '')
      + (m.install.error ? ` · ${m.install.error}` : ''));
  $('btn-install').textContent = m.installed ? 'Réinstaller le mineur officiel' : 'Télécharger le mineur officiel';
  $('btn-install').disabled = m.install.busy;
  $('cfg-antivirus').classList.toggle('hidden', !m.windows);
  setText('cfg-miner-dir', m.install_dir);
  $('cfg-antivirus-doc').href = m.antivirus_doc;
}

async function openConfig(focusId) {
  $('ctx-menu').style.display = 'none';
  if (!lastData) await fetchState();
  if (!lastData) return;
  const s = lastData, c = s.config;
  $('cfg-address').value = c.address; $('cfg-address').classList.remove('invalid');
  $('cfg-worker').value = c.worker;
  drawPools(c.pools);
  const sl = $('cfg-threads');
  sl.max = s.cpu.threads; sl.value = c.threads; updateThreadsLabel();
  setText('cfg-threads-hint', `0 = conseillé pour ce processeur : ${s.advice.threads} threads (${s.advice.why}).`);
  $('cfg-priority').value = String(c.priority);
  $('cfg-hugepages').checked = c.huge_pages; $('cfg-autostart').checked = c.autostart;
  $('cfg-minerpath').value = c.miner_path;
  $('cfg-price').value = c.price_eur; $('cfg-tdp').value = c.tdp_watts; $('cfg-fixed').value = c.fixed_watts; $('cfg-kwh').value = c.kwh_price;
  setText('cfg-error', '');
  renderMinerStatus(s);
  $('config-modal').classList.remove('hidden');
  if (typeof focusId === 'string') { $(focusId).classList.add('invalid'); $(focusId).focus(); }
}

async function saveConfig() {
  const body = {
    address: $('cfg-address').value.trim(), worker: $('cfg-worker').value.trim(), pools: readPools(),
    threads: Number($('cfg-threads').value || 0), priority: Number($('cfg-priority').value || 0),
    huge_pages: $('cfg-hugepages').checked, autostart: $('cfg-autostart').checked, miner_path: $('cfg-minerpath').value.trim(),
    price_eur: String($('cfg-price').value || 0).replace(',', '.'), kwh_price: String($('cfg-kwh').value || 0).replace(',', '.'),
    tdp_watts: Number($('cfg-tdp').value || 0), fixed_watts: Number($('cfg-fixed').value || 0),
  };
  try {
    const out = await api('/api/config', { method: 'PUT', body });
    closeModal('config-modal');
    if (out.restart_needed) {
      const r = await api('/api/miner/restart', { method: 'POST' }).catch((e) => ({ message: `✕ ${e.message}` }));
      toast(`✓ Config sauvegardée · ${r.message || r.error}`);
    } else toast('✓ Config sauvegardée');
  } catch (e) { setText('cfg-error', `✕ ${e.message}`); return; }
  setTimeout(() => { fetchState(); loadHistory(); loadDaily(); }, 800);
}
$('cfg-save').addEventListener('click', saveConfig);
async function install() {
  try { const out = await api('/api/miner/install', { method: 'POST' }); toast(out.message); } catch (e) { toast(`✕ ${e.message}`, 8000); }
  fetchState();
}
$('btn-install').addEventListener('click', install);
async function defenderExclusion() {
  const dir = lastData ? lastData.miner.install_dir : 'miner';
  if (!window.confirm(`Ajouter ce seul dossier aux exclusions de Windows Defender ?\n\n${dir}\n\nWindows va demander l'autorisation administrateur. L'antivirus reste actif pour tout le reste du PC.`)) return;
  const b = $('btn-defender');
  b.disabled = true; toast('Acceptez l\'invite Windows pour continuer…', 8000);
  try { const out = await api('/api/miner/defender-exclusion', { method: 'POST' }); toast(`✓ ${out.message}`, 8000); } catch (e) { toast(`✕ ${e.message}`, 10000); }
  b.disabled = false;
  fetchState();
}
$('btn-defender').addEventListener('click', defenderExclusion);

// ---------- Optimisation ----------
function openOptimize() {
  if (!lastData) return;
  const s = lastData, cpu = s.cpu, a = s.advice, L = s.miner.live;
  const l3 = cpu.l3 ? `${nf(cpu.l3 / 1048576, 0)} Mo` : 'inconnu';
  const sub = (title, value) => el('div', { class: 'subcard' }, el('div', { class: 'metric-title' }, title), el('div', { class: 'sv' }, value));
  const tips = a.tips.map((t) => el('li', { class: `opt-tip ${t.level}` }, el('strong', {}, t.title), el('p', {}, t.text),
    t.command ? el('div', { class: 'cmd' }, el('code', {}, t.command),
      el('button', { class: 'btn btn-sm', type: 'button', onclick: (e) => { navigator.clipboard.writeText(t.command); e.target.textContent = 'Copiée ✓'; } }, 'Copier')) : ''));
  $('opt-body').replaceChildren(
    el('div', { class: 'cfg-section' }, el('h3', {}, 'Ce processeur'),
      el('div', { class: 'grid-5', style: 'grid-template-columns:repeat(3,minmax(0,1fr))' },
        sub('Processeur', cpu.model), sub('Cœurs / threads', `${cpu.cores ?? '?'} / ${cpu.threads}`), sub('Cache L3', l3),
        sub('Système', `${cpu.platform}${cpu.wsl ? ' (WSL)' : ''}`), sub('Threads actuels', String(s.threads)),
        sub('Hashrate actuel', L ? fmtHr(L.hr60s || L.hr10s) : 'mineur arrêté'))),
    el('div', { class: 'cfg-section' }, el('h3', {}, 'Réglage conseillé'),
      el('p', { style: 'margin-bottom:10px;font-size:0.8rem' }, el('strong', { style: 'color:var(--coin)' }, `${a.threads} threads`), el('span', { class: 'muted' }, ` (${a.why}).`)),
      el('div', { class: 'field' }, el('label', {}, el('span', {}, 'Threads à appliquer'), el('strong', { id: 'opt-lbl', style: 'color:var(--coin)' }, String(a.threads))),
        el('input', { type: 'range', id: 'opt-threads', min: 1, max: cpu.threads, value: a.threads, oninput: (e) => setText('opt-lbl', e.target.value) }))),
    el('div', { class: 'cfg-section' }, el('h3', {}, 'Conseils'), el('ul', { class: 'opt-tips' }, tips)),
    el('p', { class: 'cfg-hint' }, 'Astuce : compare le hashrate 15 min avant et après un changement ; les 10 premières secondes ne sont pas représentatives.'));
  $('opt-modal').classList.remove('hidden');
}
$('opt-apply').addEventListener('click', async (e) => {
  const t = Number($('opt-threads').value || 0);
  e.currentTarget.disabled = true;
  try {
    const out = await api('/api/optimize', { method: 'POST', body: { threads: t } });
    closeModal('opt-modal');
    toast(out.message || `✓ Réglé sur ${t} threads${lastData && lastData.miner.running ? '' : ' (appliqué au prochain démarrage)'}`);
  } catch (err) { toast(`✕ ${err.message}`, 8000); }
  e.currentTarget.disabled = false;
  fetchState();
});

// ---------- Actions ----------
async function control(action) {
  if (action === 'stop' && !confirmStop()) return;
  try {
    const out = await api(`/api/miner/${action}`, { method: 'POST' });
    toast(out.message || '✓');
  } catch (e) {
    toast(`✕ ${e.message}`, 9000);
    if (action === 'start' && lastData && !lastData.config.address) openConfig('cfg-address');
  }
  setTimeout(fetchState, 800);
}
let stopArmed = 0;
function confirmStop() {
  if (Date.now() - stopArmed < 3000) { stopArmed = 0; return true; }
  stopArmed = Date.now(); toast('Clique encore sur « Arrêter » pour confirmer'); return false;
}
$('btn-start').addEventListener('click', () => control('start'));
$('btn-pause').addEventListener('click', () => control('pause'));
$('btn-resume').addEventListener('click', () => control('resume'));
$('btn-stop').addEventListener('click', () => control('stop'));
$('btn-config').addEventListener('click', () => openConfig());
$('btn-optimize').addEventListener('click', openOptimize);
let quitArmed = 0;
$('btn-quit').addEventListener('click', async () => {
  if (Date.now() - quitArmed > 3000) { quitArmed = Date.now(); toast('Clique encore sur ✕ pour arrêter le cockpit (le mineur continue)'); return; }
  await api('/api/shutdown', { method: 'POST' }).catch(() => {});
  document.body.replaceChildren(el('div', { class: 'card stop-screen' }, 'Cockpit arrêté. Le mineur continue de miner. Relance le cockpit pour le suivre.'));
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { closeModal('config-modal'); closeModal('opt-modal'); }
  else if ((e.key === 'c' || e.key === 'C') && !e.ctrlKey && !e.metaKey && !isOpen('config-modal') && !isOpen('opt-modal')
    && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) openConfig();
});

// Clic droit centralisé
let ctxTargetText = '';
document.addEventListener('contextmenu', (e) => {
  if (e.target.closest('input, textarea, .modal-backdrop')) return;
  e.preventDefault();
  ctxTargetText = window.getSelection().toString() || e.target.innerText || '';
  const m = $('ctx-menu');
  m.style.left = `${Math.min(e.clientX, window.innerWidth - 210)}px`;
  m.style.top = `${Math.min(e.clientY, window.innerHeight - 190)}px`;
  m.style.display = 'block';
});
document.addEventListener('click', () => { $('ctx-menu').style.display = 'none'; });
$('ctx-menu').addEventListener('click', (e) => {
  const a = e.target.dataset.ctx;
  if (a === 'config') openConfig();
  else if (a === 'copy' && ctxTargetText) { navigator.clipboard.writeText(ctxTargetText.trim()); toast('Copié'); }
  else if (a === 'refresh') { fetchState(); loadHistory(); loadDaily(); renderLog(); }
  else if (a === 'pause' || a === 'resume') control(a);
});

renderSupport($('support-box'));
syncPeriod();
fetchState();
renderLog();
loadHistory();
loadDaily();
setInterval(fetchState, 3000);
setInterval(renderLog, 5000);
setInterval(loadHistory, 30000);
setInterval(loadDaily, 60000);
