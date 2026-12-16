// Courbes en SVG, sans bibliothèque : copié tel quel depuis axeos-cockpit (static/charts.js, axeos D-027).
// Chaque graphique a un résumé texte et un tableau des valeurs, lisibles sans la courbe.

const SVG = 'http://www.w3.org/2000/svg';
const W0 = 640;
const H0 = 200;
const PAD = { top: 12, right: 14, bottom: 26, left: 56 };
const TABLE_ROWS = 48;

let uid = 0;

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) n.setAttribute(k, v);
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) n.append(k instanceof Node ? k : String(k));
  return n;
}

function svgEl(tag, attrs = {}) {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
}

function niceTicks(min, max, count = 4) {
  if (min === max) {
    // Valeur constante : 0 partout donne l'axe 0 → 4 (pas de « -0 »), sinon ± la moitié de la valeur.
    if (min === 0) max = 4;
    else {
      const d = Math.abs(min) / 2;
      min -= d;
      max += d;
    }
  }
  const raw = (max - min) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || raw;
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;
  const ticks = [];
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Number(v.toPrecision(12)));
  return { lo, hi, ticks };
}

const timeFmt = (span) => (span <= 86400
  ? new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit' })
  : new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short' }));
const fullFmt = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

/**
 * Graphique en lignes.
 * @param {object} o
 * @param {string} o.title     titre
 * @param {string} o.unit      unité affichée (ex. « TH/s »)
 * @param {number[]} o.times   instants (secondes)
 * @param {{label: string, values: (number|null)[]}[]} o.series  une ou deux séries
 * @param {(v: number) => string} o.fmt  format d'une valeur
 * @param {boolean} [o.zero]   l'axe part de 0
 * @param {{t: number, label: string}[]} [o.markers]  changements de pool
 * @param {[number, number]} o.range  début et fin de la période (secondes)
 * @param {number} [o.width]  largeur du dessin (format large pour la Vue d'ensemble)
 * @param {number} [o.height]
 */
export function lineChart(o) {
  const W = o.width || W0;
  const H = o.height || H0;
  const id = `chart-${++uid}`;
  const [t0, t1] = o.range;
  const all = o.series.flatMap((s) => s.values).filter((v) => v !== null && v !== undefined && Number.isFinite(v));
  const fig = el('figure', { class: 'chart', 'aria-labelledby': `${id}-cap` });
  const head = el('figcaption', { id: `${id}-cap` }, el('strong', {}, o.title), ` (${o.unit})`);
  fig.append(head);

  if (!all.length) {
    fig.append(el('p', { class: 'muted chart-empty' }, 'Pas encore de données sur cette période.'));
    return fig;
  }

  const { lo, hi, ticks } = niceTicks(o.zero ? Math.min(0, ...all) : Math.min(...all), Math.max(...all));
  const x = (t) => PAD.left + ((t - t0) / Math.max(1, t1 - t0)) * (W - PAD.left - PAD.right);
  const y = (v) => PAD.top + (1 - (v - lo) / Math.max(1e-12, hi - lo)) * (H - PAD.top - PAD.bottom);

  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart-svg', 'aria-hidden': 'true', focusable: 'false' });
  for (const v of ticks) {
    svg.append(svgEl('line', { x1: PAD.left, x2: W - PAD.right, y1: y(v), y2: y(v), class: 'chart-grid' }));
    const lab = svgEl('text', { x: PAD.left - 6, y: y(v) + 4, class: 'chart-label', 'text-anchor': 'end' });
    lab.textContent = o.fmt(v);
    svg.append(lab);
  }
  const tf = timeFmt(t1 - t0);
  for (let i = 0; i <= 4; i += 1) {
    const t = t0 + ((t1 - t0) * i) / 4;
    const lab = svgEl('text', { x: x(t), y: H - 6, class: 'chart-label', 'text-anchor': i === 0 ? 'start' : i === 4 ? 'end' : 'middle' });
    lab.textContent = tf.format(new Date(t * 1000));
    svg.append(lab);
  }
  for (const mk of o.markers || []) {
    if (mk.t < t0 || mk.t > t1) continue;
    const line = svgEl('line', { x1: x(mk.t), x2: x(mk.t), y1: PAD.top, y2: H - PAD.bottom, class: 'chart-marker' });
    const tip = svgEl('title');
    tip.textContent = mk.label;
    line.append(tip);
    svg.append(line);
  }
  // Un intervalle sans donnée coupe la ligne au lieu de la relier.
  const gap = o.gap || Infinity;
  o.series.forEach((s, si) => {
    let d = '';
    let prevT = null;
    s.values.forEach((v, i) => {
      if (v === null || v === undefined || !Number.isFinite(v)) { prevT = null; return; }
      const t = o.times[i];
      d += `${prevT === null || t - prevT > gap ? 'M' : 'L'}${x(t).toFixed(1)},${y(v).toFixed(1)}`;
      prevT = t;
    });
    // Sous la première courbe d'un axe partant de 0 : un voile néon, comme le cockpit d'origine.
    if (si === 0 && o.zero && d) {
      const base = y(Math.max(lo, 0)).toFixed(1);
      const area = d.split('M').filter(Boolean).map((seg) => {
        const pts = seg.split('L');
        const first = pts[0].split(',')[0];
        const lastX = pts[pts.length - 1].split(',')[0];
        return `M${first},${base}L${seg}L${lastX},${base}Z`;
      }).join('');
      svg.append(svgEl('path', { d: area, class: 'chart-area s1' }));
    }
    svg.append(svgEl('path', { d, class: `chart-line s${si + 1}` }));
  });
  fig.append(svg);

  // Légende et résumé texte.
  const summary = o.series.map((s) => {
    const vals = s.values.filter((v) => v !== null && v !== undefined && Number.isFinite(v));
    if (!vals.length) return el('li', {}, el('span', { class: `swatch s${o.series.indexOf(s) + 1}` }), `${s.label} : aucune donnée`);
    const last = vals[vals.length - 1];
    const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
    return el('li', {}, el('span', { class: `swatch s${o.series.indexOf(s) + 1}`, 'aria-hidden': 'true' }),
      `${s.label} : dernière ${o.fmt(last)}, moyenne ${o.fmt(avg)}, min ${o.fmt(Math.min(...vals))}, max ${o.fmt(Math.max(...vals))}`);
  });
  fig.append(el('ul', { class: 'chart-summary' }, summary));
  if ((o.markers || []).some((mk) => mk.t >= t0)) {
    fig.append(el('p', { class: 'muted chart-markers' }, 'Traits pointillés : changement de pool.'));
  }

  // Tableau des valeurs (échantillonné), pour le clavier et les lecteurs d'écran.
  const step = Math.max(1, Math.ceil(o.times.length / TABLE_ROWS));
  const rows = [];
  for (let i = 0; i < o.times.length; i += step) {
    rows.push(el('tr', {}, el('th', { scope: 'row' }, fullFmt.format(new Date(o.times[i] * 1000))),
      ...o.series.map((s) => el('td', {}, s.values[i] === null || s.values[i] === undefined ? '—' : o.fmt(s.values[i])))));
  }
  fig.append(el('details', { class: 'chart-table' },
    el('summary', {}, 'Tableau des valeurs'),
    el('div', { class: 'table-wrap' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Heure'), ...o.series.map((s) => el('th', { scope: 'col' }, `${s.label} (${o.unit})`)))),
      el('tbody', {}, rows)))));
  return fig;
}
