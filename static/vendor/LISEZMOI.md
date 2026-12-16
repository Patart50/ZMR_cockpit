# Bibliothèques embarquées

Servies par le cockpit, sans CDN. Fichiers copiés tels quels : leur empreinte est vérifiée par `tests/test_soutien.py`.

| Fichier | Origine | Version | Licence | SHA-256 |
|---|---|---|---|---|
| `qrcode.js` | [qrcode-generator](https://www.npmjs.com/package/qrcode-generator) (Kazuhiko Arase), fichier `qrcode.js` du paquet npm, copié depuis axeos-cockpit | 1.5.2 | MIT (en tête du fichier) | `18ae399f81182bc9de916e9c77b195df20cc58d6f2d55a62b085a299f1bf1780` |

Chargé comme script classique : il définit la fonction globale `qrcode`, utilisée par `static/apropos.js` pour dessiner les QR codes des adresses de don dans la page, sans appel réseau.
