# Journal des versions

## 1.2.1 — 2026-12-17

- Correctif : avec un vrai XMRig lancé, la console affichait « échantillonnage : object of type 'int' has no len() » toutes les 5 secondes, et le hashrate, l'historique et les gains n'étaient pas relevés. XMRig donne le nombre de threads du processeur sous forme d'entier dans `/2/summary` ; le cockpit attendait une liste. La lecture du résumé accepte maintenant les deux et ignore les champs de type inattendu.

## 1.2.0 — 2026-12-17

Windows : mineur bloqué par l'antivirus.

- Bouton « 🛡 Autoriser le dossier du mineur dans Defender » dans la configuration : ajoute une exclusion Windows Defender pour le seul dossier `miner\`, après confirmation et accord dans l'invite administrateur (UAC). Rien d'autre n'est modifié.
- Messages clairs quand l'antivirus bloque le lancement (erreurs Windows 225 et 226), retire `xmrig-zecnero.exe` pendant l'installation, ou l'a mis en quarantaine plus tard (alerte « Mineur disparu » sur le tableau de bord).
- L'archive est désormais extraite dans un sous-dossier de `miner\` : une exclusion posée sur ce dossier couvre aussi l'installation.
- Nouvelle page [docs/ANTIVIRUS.md](docs/ANTIVIRUS.md) : pourquoi le faux positif, vérification SHA-256, exclusion manuelle, restauration depuis la quarantaine, cas particuliers.

## 1.1.0 — 2026-12-16

Nouveau design, repris du cockpit Multi-RX.

- Jauge de hashrate en demi-cercle (pic 24 h, barres de la dernière heure), anneaux température / CPU / RAM, puissance estimée, huge pages, uptime, ping.
- Cartes « Chance de bloc » et « Gains (estimés) », ruban réseau, grille « Énergie & rentabilité » (coût, bilan, seuil de rentabilité, cumuls).
- Historique par minute en base (hashrate moyen et pic, température, CPU, énergie, gains espérés) : graphiques hashrate et température, gains et cumul, de 1 h à 30 j ; tableau des gains par jour.
- Tableaux des meilleures difficultés et des paiements, carte du compte pool avec workers, charge par cœur, console en couleurs.
- Boutons Pause et Reprendre (API du mineur en lecture-écriture, toujours locale et protégée par jeton).
- Alerte bloc (son, notification) quand la pool compte un nouveau bloc trouvé par votre adresse.
- Électricité : TDP du processeur et watts hors processeur remplacent la consommation fixe.
- Pool : la part du réseau détenue par la pool (`warning.networkShare`) est affichée comme une statistique, plus comme un avertissement.

## 1.0.0 — 2026-12-16

Première version publique.

- Minage Zecnero (ZMR) sur processeur avec le mineur officiel xmrig-zecnero, sans nœud à installer.
- Pool officielle `stratum.zecnero.org` par défaut : TLS (port 3334, empreinte du certificat vérifiée), puis port 3333 sans TLS en secours ; jusqu'à 5 pools, dans l'ordre de secours.
- Adresse de paiement unifiée `nu1…` vérifiée par sa somme de contrôle Bech32m, avec un message clair pour les adresses refusées par la pool (N1…, testnet, Zcash).
- Téléchargement du mineur depuis `downloads.zecnero.org`, empreinte SHA-256 vérifiée avec le fichier `SHA256SUMS` de la version.
- Tableau de bord : jauge de hashrate, shares, huge pages, MSR, compte sur la pool (solde, immature, payé, workers), réseau et gains estimés, électricité, historique de 1 heure à 1 an, journal du mineur.
- Bouton « Optimiser le CPU » : threads conseillés selon le cache L3, conseils huge pages, MSR, WSL, antivirus, chaleur.
- Encart « Auteur et soutien » repris de commun-crypto (GitHub Sponsors, BTC, EVM, QR codes dessinés localement).
