# zmr-cockpit

Cockpit local pour miner **Zecnero (ZMR)** avec votre processeur, depuis une seule page : la pool officielle par défaut, **aucun nœud à installer**, le mineur officiel téléchargé et vérifié pour vous, un bouton pour **optimiser le CPU**, et le suivi de votre compte sur la pool.

![Tableau de bord : jauge de hashrate, température, CPU, RAM, énergie, historique et compte sur la pool](docs/captures/tableau-de-bord.png)

*Captures faites avec un mineur et une pool simulés : l'adresse est fictive et les montants sont inventés.*

## Fonctions

- **Démarrer / Arrêter** le mineur officiel [xmrig-zecnero](https://gitlab.com/zecnero/xmrig-zecnero) (algorithme `rx/zecnero2`, sans frais de développeur).
- **Pool officielle** `stratum.zecnero.org` réglée d'avance : en TLS (port 3334, empreinte du certificat vérifiée), avec le port 3333 sans TLS en secours. Vous pouvez avoir jusqu'à 5 pools : le mineur passe à la suivante si la première ne répond plus.
- **Adresse de paiement** `nu1…` vérifiée avant l'enregistrement (somme de contrôle Bech32m). Une adresse refusée par la pool (transparente `N1…`, testnet, Zcash) est expliquée.
- **Démarrer, Pause, Reprendre, Arrêter** : la pause laisse le mineur lancé (dataset RandomX gardé en mémoire) et reprend en une seconde.
- **Tableau de bord** au design du cockpit Multi-RX : jauge de hashrate avec pic sur 24 h et barres de la dernière heure, anneaux **température / CPU / RAM**, puissance estimée, huge pages, uptime et ping.
- **Chance de bloc** : probabilité que votre PC trouve un bloc pour la pool en 24 h, 7 j et 30 j, part du réseau, meilleures difficultés de la session.
- **Énergie et rentabilité** : puissance estimée (TDP × charge CPU + watts hors processeur), coût par jour, revenu et bilan espérés, seuil de rentabilité, gains et coût d'aujourd'hui et cumulés.
- **Charge par cœur** et **console** du mineur en couleurs.
- **Compte sur la pool** : disponible, immature, payé, en cours d'envoi, hashrate vu par la pool comparé à celui du mineur, vos workers (ce PC est repéré) et vos derniers paiements.
- **Réseau et gains estimés** : hashrate du réseau, récompense par bloc, ZMR par jour, conversion en € si vous saisissez un cours, coût de l'électricité et gain net.
- **Historique** de 1 h à 30 j : hashrate moyen et pic avec la température, gains par intervalle et cumul, et un tableau des gains par jour.
- **Alerte bloc** (son et notification) quand la pool compte un nouveau bloc trouvé par votre adresse.
- **⚡ Optimiser le CPU** : détecte votre processeur et conseille le bon nombre de threads, avec les réglages propres à votre système (huge pages, MSR, WSL, antivirus, chaleur). Un clic applique le réglage.

![Fenêtre « Optimiser le processeur » : réglage conseillé et conseils](docs/captures/optimiser.png)

## Démarrage rapide

Il faut **Python 3.10 ou plus récent** ([python.org](https://www.python.org/downloads/) ; sous Windows, cochez « Add python.exe to PATH »). Rien d'autre à installer.

1. Téléchargez ce dépôt (bouton **Code > Download ZIP**) et décompressez-le.
2. Lancez le cockpit :
   - **Windows** : double-clic sur `lancer-windows.bat` ;
   - **Linux, macOS, WSL** : `./lancer-linux.sh` (ou `python3 zmr_cockpit.py`).
3. Le navigateur s'ouvre sur `http://127.0.0.1:8075/`. Ouvrez **⚙ Paramètres** :
   - collez votre **adresse de paiement** `nu1…` (créée avec le [portefeuille Zecnero](https://zecnero.org/mainnet)) ;
   - choisissez un **nom de worker** pour reconnaître ce PC sur la pool ;
   - cliquez sur **Télécharger le mineur officiel**, puis **Enregistrer**.
4. Cliquez sur **⚡ Optimiser le CPU**, puis **Appliquer**.
5. Cliquez sur **▶ Démarrer**. Le hashrate apparaît après la préparation du dataset RandomX (quelques dizaines de secondes). La pool voit votre worker au bout de quelques minutes.

Pour arrêter le cockpit : bouton **✕** en haut à droite, ou Ctrl+C dans le terminal. **Le mineur continue de tourner** : arrêtez-le d'abord avec **■ Arrêter** si vous voulez tout couper. À la relance, le cockpit retrouve le mineur en marche.

![Fenêtre des paramètres : adresse de paiement, worker, pools, processeur, mineur, électricité](docs/captures/parametres.png)

## Paramètres

| Réglage | Explication |
|---|---|
| Adresse de paiement | Adresse unifiée `nu1…`. La pool officielle paie en PPLNS, à partir de 0,5 ZMR, après 100 confirmations (environ 2 heures). Elle ne paie pas les adresses `N1…` (réservées au minage solo). |
| Nom du worker | Envoyé à la pool sous la forme `adresse.worker`. Lettres, chiffres, `-` et `_`, 32 caractères au plus. |
| Pools | Dans l'ordre : la première pool active sert, les suivantes prennent le relais en cas de panne. Pour chaque pool : hôte, port, TLS, empreinte TLS facultative, identifiant (vide = `adresse.worker`) et mot de passe. **Rétablir la pool officielle** remet ses deux ports (TLS puis sans TLS) en tête. |
| Threads | 0 = le nombre conseillé pour ce processeur. Voir « Optimisation » ci-dessous. |
| Priorité | De 0 à 5. À 1, le PC reste utilisable pendant le minage. |
| Huge pages | Fortement conseillé : de 20 à 30 % de hashrate en plus. |
| Démarrer à l'ouverture | Lance le mineur dès que le cockpit démarre. |
| Mineur | **Télécharger le mineur officiel** récupère la version `mainnet-v1.0.0` sur `downloads.zecnero.org`. Vous pouvez aussi indiquer le chemin d'un xmrig-zecnero déjà installé. |
| Gains et énergie | Cours du ZMR en €, TDP du processeur, watts hors processeur et prix du kWh, tous facultatifs. Ils servent au calcul de la puissance, du coût et du bilan. |

Les statistiques de compte ne sont lues que pour la pool officielle : pour une autre pool, consultez son site.

## Optimisation du processeur

Le bouton **⚡ Optimiser le CPU** fait ces vérifications pour vous. Voici ce qu'il explique :

- **Un thread par 2 Mo de cache L3.** RandomX garde 2 Mo de données par thread dans le cache L3. Au-delà, le cache déborde : le hashrate stagne ou baisse, et la consommation augmente. Par exemple, un Intel Core i5-1135G7 (8 Mo de L3) donne son meilleur résultat avec 4 threads, et un processeur à 32 Mo de L3 (Ryzen 7 5800X, par exemple) avec 16 threads.
- **Huge pages.** Elles évitent au processeur de perdre du temps à traduire les adresses mémoire.
  - **Linux** : `sudo sysctl -w vm.nr_hugepages=1280`, à refaire après chaque redémarrage. Le cockpit affiche la commande exacte.
  - **Windows** : lancez une fois `lancer-windows.bat` en administrateur (clic droit > Exécuter en tant qu'administrateur). Le mineur s'accorde alors le droit « Verrouiller les pages en mémoire ». Redémarrez ensuite le PC.
  - **macOS** : non disponible.
- **MSR** (de 5 à 15 % de plus) : le mineur ajuste quelques registres du processeur s'il tourne en root (Linux) ou en administrateur (Windows). C'est impossible sous WSL : le message `FAILED TO APPLY MSR MOD` y est normal et sans gravité.
- **Portables** : branchez le chargeur et choisissez le mode d'énergie « Performances ». Si le hashrate baisse au bout de 10 minutes, le processeur chauffe : retirez un thread.
- **Mesure** : comparez le hashrate sur 15 minutes avant et après un changement. Les premières secondes ne sont pas représentatives.

## Principes

- Tourne **sur votre machine** et n'est joignable que depuis elle (`127.0.0.1`). Aucune télémétrie, aucune publicité.
- Vers Internet, le cockpit ne contacte que :
  - `pool.zecnero.org`, pour les statistiques de la pool et de votre compte, au plus une fois par minute, comme la pool le demande ;
  - `downloads.zecnero.org`, seulement quand vous cliquez sur **Télécharger le mineur officiel**.
- Le mineur, lui, se connecte aux pools que vous avez choisies.
- **Mineur vérifié** : l'archive téléchargée doit avoir l'empreinte SHA-256 publiée dans le fichier `SHA256SUMS` de la même version. Sinon elle est rejetée et rien n'est installé. Pour aller plus loin, vérifiez vous-même la signature `SHA256SUMS.asc` avec la clé publiée sur [zecnero.org/mainnet](https://zecnero.org/mainnet).
- Un seul fichier Python, **aucune dépendance** (bibliothèque standard uniquement). Sous Linux, température, CPU et RAM sont lus dans `/proc` et `/sys`. Sous Windows et macOS, installez `psutil` (`pip install psutil`) pour la charge par cœur et la température ; sans lui, Windows affiche quand même le CPU et la RAM.
- Vos données restent dans le dossier du cockpit :
  - `config.json` : adresse, pools et réglages ;
  - `zmr-cockpit.db` : historique ;
  - `miner/` : le mineur ;
  - `logs/` : les journaux du mineur.
- Protégé contre les pages web malveillantes : jeton différent à chaque démarrage, contrôle des en-têtes `Host` et `Origin`, aucun CORS, politique de sécurité du contenu stricte.

## Limites

- Les **gains estimés** sont une moyenne statistique : votre part du hashrate du réseau, multipliée par le nombre de blocs par jour et la récompense, moins 1 % de frais de pool et 3 % de part fondateur. Les gains réels varient d'un jour à l'autre.
- **Antivirus** : Windows Defender classe souvent les mineurs comme « applications potentiellement indésirables » (faux positif connu) et peut bloquer ou supprimer `xmrig-zecnero.exe`. Dans **⚙ Configuration**, le bouton **🛡 Autoriser le dossier du mineur dans Defender** ajoute une exclusion pour ce seul dossier, après votre accord dans l'invite administrateur de Windows ; réinstallez ensuite le mineur. Ne désactivez pas l'antivirus. Détails, méthode manuelle, vérification SHA-256 et cas particuliers (autre antivirus, PC d'entreprise, Smart App Control) : [docs/ANTIVIRUS.md](docs/ANTIVIRUS.md).
- Le mineur officiel existe pour Linux et Windows en x86_64, et pour macOS. Sur un autre processeur (ARM sous Linux, par exemple), indiquez le chemin d'un mineur compilé vous-même.
- L'historique n'est enregistré que lorsque le cockpit tourne.
- La **température** reste « N/A » sous WSL et dans une machine virtuelle : Windows ne la transmet pas. La **puissance** est une estimation à partir du TDP, pas une mesure à la prise.
- Outil fourni sans garantie. Rien ici n'est un conseil financier ou fiscal.

## Options de lancement

```sh
python3 zmr_cockpit.py --port 8075      # port de la page
python3 zmr_cockpit.py --data ~/zmr     # dossier de config.json, de l'historique et du mineur
python3 zmr_cockpit.py --no-browser     # ne pas ouvrir le navigateur
python3 zmr_cockpit.py --version
```

## Développement

```sh
pip install "pytest>=8" "ruff>=0.6"
ruff check .
pytest -q
```

Les tests utilisent un faux mineur (`tests/fake_xmrig.py`) et une pool simulée : ils ne contactent aucun serveur.

## Auteur et soutien

Créé par [Arnaud (Patart50)](https://github.com/Patart50). L'outil est gratuit, sans publicité ni compte.

Pour soutenir le projet :
- [GitHub Sponsors](https://github.com/sponsors/Patart50) ;
- ou en crypto, depuis l'encart « Auteur et soutien » en bas de la page du cockpit. Les adresses sont identiques à celles des autres outils du programme ([commun-crypto](https://github.com/Patart50/commun-crypto)), et la CI vérifie qu'elles le restent.

## Licence

[AGPL-3.0](LICENSE).
