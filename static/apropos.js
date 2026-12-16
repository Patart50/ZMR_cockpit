// zmr-cockpit — encart « Auteur et soutien » : auteur, GitHub Sponsors, adresses de don et QR codes.
// Repris de axeos-cockpit (static/apropos.js). Les QR codes sont dessinés dans la page (qrcode-generator
// embarqué, static/vendor), sans appel réseau. Les adresses viennent uniquement de support.js.

import { AUTHOR, SPONSORS_URL, DONATION_ADDRESSES } from './support.js';

const SVG = 'http://www.w3.org/2000/svg';

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined) continue;
    if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) n.append(c instanceof Node ? c : String(c));
  return n;
}

/** QR code en SVG : un rectangle par module foncé, marge de 4 modules (norme). */
export function qrSvg(text, label) {
  if (typeof window.qrcode !== 'function') return el('p', { class: 'muted' }, 'QR code indisponible.');
  const qr = window.qrcode(0, 'M');
  qr.addData(text);
  qr.make();
  const n = qr.getModuleCount();
  const size = n + 8;
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', `0 0 ${size} ${size}`);
  svg.setAttribute('class', 'qr');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', label);
  svg.setAttribute('shape-rendering', 'crispEdges');
  const bg = document.createElementNS(SVG, 'rect');
  bg.setAttribute('width', size);
  bg.setAttribute('height', size);
  bg.setAttribute('fill', '#ffffff');
  svg.append(bg);
  let d = '';
  for (let r = 0; r < n; r += 1) for (let c = 0; c < n; c += 1) if (qr.isDark(r, c)) d += `M${c + 4} ${r + 4}h1v1h-1z`;
  const path = document.createElementNS(SVG, 'path');
  path.setAttribute('d', d);
  path.setAttribute('fill', '#000000');
  svg.append(path);
  return svg;
}

async function copy(text, button) {
  const old = button.textContent;
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = 'Copiée ✓';
  } catch {
    button.textContent = 'Copie impossible : sélectionnez l’adresse';
  }
  setTimeout(() => { button.textContent = old; }, 2500);
}

export function renderSupport(container) {
  container.replaceChildren(
    el('p', {}, 'zmr-cockpit est un outil libre et gratuit, créé par ',
      el('a', { href: AUTHOR.url, rel: 'noopener noreferrer', target: '_blank' }, `${AUTHOR.name} (${AUTHOR.handle})`),
      '. Il ne contient ni publicité ni télémétrie. Si le cockpit vous rend service, vous pouvez soutenir son développement :'),
    el('p', {}, el('a', { class: 'btn btn-primary', href: SPONSORS_URL, rel: 'noopener noreferrer', target: '_blank' }, '♥ GitHub Sponsors')),
    el('div', { class: 'donations' }, DONATION_ADDRESSES.map((d) => {
      const btn = el('button', { class: 'btn btn-small', type: 'button' }, 'Copier l’adresse');
      btn.addEventListener('click', () => copy(d.address, btn));
      return el('article', { class: 'donation', 'aria-labelledby': `don-${d.id}` },
        el('h4', { id: `don-${d.id}` }, d.label),
        qrSvg(d.qr, `QR code de l’adresse ${d.label}`),
        el('p', { class: 'muted small' }, d.networks),
        el('p', { class: 'address mono' }, d.address),
        btn,
        el('p', { class: 'warn small' }, d.warning));
    })),
    el('p', { class: 'muted small' }, 'Vérifiez toujours l’adresse collée ou scannée avant d’envoyer : une transaction crypto ne s’annule pas.'));
}
