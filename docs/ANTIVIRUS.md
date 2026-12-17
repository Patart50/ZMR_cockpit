# Windows Defender bloque le mineur

Sous Windows, il arrive que le mineur ne démarre pas, ou qu'il disparaisse juste après l'installation. Windows Defender (ou un autre antivirus) affiche alors une alerte du type :

- `PUA:Win32/CoinMiner` ou `Trojan:Win64/CoinMiner` pour `xmrig-zecnero.exe` ;
- `HackTool:Win64/WinRing0` pour `WinRing0x64.sys`, le pilote qui sert à l'optimisation MSR.

## Pourquoi

XMRig, dont `xmrig-zecnero` est une version, est un logiciel libre de minage. Des logiciels malveillants l'embarquent pour miner en cachette sur les PC infectés. Les antivirus le classent donc comme « application potentiellement indésirable », même quand c'est vous qui l'installez volontairement. C'est un faux positif connu, pas un signe que le fichier a été modifié.

Le pilote `WinRing0x64.sys` est signalé pour une autre raison : il donne un accès bas niveau au processeur. Sans lui, le mineur fonctionne quand même, seulement sans le gain MSR (5 à 15 %).

## Ce que le cockpit vérifie déjà

Le cockpit télécharge le mineur uniquement depuis `downloads.zecnero.org`, en HTTPS, et compare son empreinte SHA-256 avec le fichier `SHA256SUMS` publié pour la même version. Si l'empreinte diffère, le fichier est rejeté et rien n'est installé.

Pour vérifier vous-même, dans PowerShell :

```powershell
Get-FileHash .\xmrig-zecnero-windows-x86_64.zip -Algorithm SHA256
```

puis comparez avec la ligne `xmrig-zecnero-windows-x86_64.zip` de https://downloads.zecnero.org/mainnet-v1.0.0/SHA256SUMS.

## Solution : autoriser le seul dossier du mineur

L'idée est d'exclure **un seul dossier**, celui où le cockpit installe le mineur (`miner\` à côté de `zmr_cockpit.py`, ou dans le dossier donné par `--data`). Defender reste actif partout ailleurs. Ne désactivez jamais l'antivirus en entier.

### Avec le bouton du cockpit (le plus simple)

1. Ouvrez **⚙ Configuration**, section « Mineur officiel xmrig-zecnero ».
2. Cliquez sur **🛡 Autoriser le dossier du mineur dans Defender** et confirmez.
3. Windows affiche son invite administrateur (UAC). Acceptez : le cockpit lance `Add-MpPreference -ExclusionPath` sur ce dossier, et rien d'autre.
4. Cliquez sur **Réinstaller le mineur officiel**, puis démarrez le minage.

Le cockpit ne peut rien faire sans votre accord dans l'invite Windows. Si vous la refusez, aucune exclusion n'est ajoutée.

### À la main, par Sécurité Windows

1. Menu Démarrer > **Sécurité Windows** > **Protection contre les virus et menaces**.
2. Sous « Paramètres de protection contre les virus et menaces », **Gérer les paramètres**.
3. Tout en bas, **Ajouter ou supprimer des exclusions** > **Ajouter une exclusion** > **Dossier**.
4. Choisissez le dossier `miner` du cockpit (son chemin exact est affiché dans la configuration).

### À la main, par PowerShell

Dans un PowerShell lancé en administrateur, en remplaçant le chemin par celui affiché dans la configuration :

```powershell
Add-MpPreference -ExclusionPath "C:\chemin\vers\ZMR_cockpit\miner"
```

Pour retirer l'exclusion plus tard :

```powershell
Remove-MpPreference -ExclusionPath "C:\chemin\vers\ZMR_cockpit\miner"
```

## Le mineur est déjà en quarantaine

Après avoir ajouté l'exclusion, le plus simple est de **réinstaller le mineur** depuis le cockpit (téléchargement neuf, empreinte vérifiée).

Vous pouvez aussi le restaurer : Sécurité Windows > Protection contre les virus et menaces > **Historique de protection**, ouvrez l'alerte du mineur puis **Actions** > **Restaurer** (ou **Autoriser sur l'appareil**).

## Cas particuliers

- **Autre antivirus** (Avast, Kaspersky, Norton, Bitdefender…) : Defender est alors en mode passif et le bouton du cockpit ne sert à rien. Ajoutez l'exception pour le dossier `miner` dans votre antivirus, en suivant sa documentation.
- **PC de travail ou géré par une entreprise** : les exclusions sont souvent interdites par l'administrateur, et miner sur ce PC peut être contraire aux règles. Ne contournez pas ce blocage : demandez à l'administrateur, ou minez sur un autre PC.
- **Smart App Control** (Windows 11) : il bloque les programmes non signés et n'accepte pas d'exclusion. Le mineur ne pourra pas tourner sous Windows tant qu'il est actif ; le cockpit fonctionne aussi sous Linux et sous WSL.
- **Navigateur** : si vous téléchargez vous-même l'archive, le navigateur peut aussi la bloquer. Le cockpit, lui, la télécharge directement et vérifie son empreinte.
