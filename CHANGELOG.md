# Journal des versions

## 1.0.0 — 2026-12-16

Première version publique.

- Minage Zecnero (ZMR) sur processeur avec le mineur officiel xmrig-zecnero, sans nœud à installer.
- Pool officielle `stratum.zecnero.org` par défaut : TLS (port 3334, empreinte du certificat vérifiée), puis port 3333 sans TLS en secours ; jusqu'à 5 pools, dans l'ordre de secours.
- Adresse de paiement unifiée `nu1…` vérifiée par sa somme de contrôle Bech32m, avec un message clair pour les adresses refusées par la pool (N1…, testnet, Zcash).
- Téléchargement du mineur depuis `downloads.zecnero.org`, empreinte SHA-256 vérifiée avec le fichier `SHA256SUMS` de la version.
- Tableau de bord : jauge de hashrate, shares, huge pages, MSR, compte sur la pool (solde, immature, payé, workers), réseau et gains estimés, électricité, historique de 1 heure à 1 an, journal du mineur.
- Bouton « Optimiser le CPU » : threads conseillés selon le cache L3, conseils huge pages, MSR, WSL, antivirus, chaleur.
- Encart « Auteur et soutien » repris de commun-crypto (GitHub Sponsors, BTC, EVM, QR codes dessinés localement).
