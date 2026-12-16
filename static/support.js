// Auteur et moyens de soutien (zmr-cockpit).
// Données copiées telles quelles depuis commun-crypto, v1.3.1 (PR commun-crypto #6, commit ca49c90 ; QR = adresse seule, commun D-012), src/support.ts :
// source unique du programme, toute modification d'adresse se fait là-bas puis se recopie ici.
// La CI compare ce fichier au dernier tag de commun-crypto (tests/test_soutien.py, job « soutien »).
// Adresses dédiées aux dons, distinctes des wallets personnels de l'auteur.

export const AUTHOR = {
  name: 'Arnaud',
  handle: 'Patart50',
  url: 'https://github.com/Patart50',
};

export const SPONSORS_URL = 'https://github.com/sponsors/Patart50';

export const DONATION_ADDRESSES = [
  {
    id: 'btc',
    label: 'Bitcoin',
    networks: 'Réseau Bitcoin uniquement (BTC)',
    address: 'bc1qd5j0yrrxp6wrk5ds0xne97hdrz5fvxjl8q22p4',
    qr: 'bc1qd5j0yrrxp6wrk5ds0xne97hdrz5fvxjl8q22p4',
    warning: 'N’envoyez pas de BTC via Lightning ni de BTC « wrappés » sur un autre réseau.',
  },
  {
    id: 'evm',
    label: 'Ethereum et réseaux EVM',
    networks: 'ETH, USDC… sur Ethereum, Arbitrum, Optimism, Base ou autre réseau compatible EVM',
    address: '0x7e4b6bad06813506b724b5ea3cc9545a7b97eba4',
    qr: '0x7e4b6bad06813506b724b5ea3cc9545a7b97eba4',
    warning: 'Adresse 0x uniquement : pas de réseau non EVM (Solana, Tron, Bitcoin…).',
  },
];
