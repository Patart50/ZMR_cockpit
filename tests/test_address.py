"""Adresse de paiement : unifiée Zecnero nu1…, somme de contrôle Bech32m."""

import pytest

import zmr_cockpit as zc
from tests.conftest import ADDR, make_nu1


def test_valid_unified_address():
    assert zc.check_address(ADDR) == (ADDR, None)
    assert zc.check_address(f"  {ADDR}  ")[0] == ADDR


def test_uppercase_accepted_mixed_case_refused():
    assert zc.check_address(ADDR.upper())[0] == ADDR
    mixed = ADDR[:10] + ADDR[10:].upper()
    assert zc.check_address(mixed)[0] is None


def test_checksum_error_detected():
    i = 40
    wrong = ADDR[:i] + ("q" if ADDR[i] != "q" else "p") + ADDR[i + 1:]
    addr, err = zc.check_address(wrong)
    assert addr is None and "somme de contrôle" in err


@pytest.mark.parametrize("raw,needle", [
    ("", "manquante"),
    ("nutest1qqqqqq", "testnet"),
    ("N1abcdefghijk", "transparente"),
    ("u1qqqqqqqqqqqq", "Zcash"),
    ("t1abcdefghijk", "Zcash"),
    ("bc1qd5j0yrrxp6wrk5ds0xne97hdrz5fvxjl8q22p4", "nu1"),
])
def test_explained_refusals(raw, needle):
    addr, err = zc.check_address(raw)
    assert addr is None and needle in err


def test_bech32_v0_checksum_is_not_bech32m():
    # Même données, constante Bech32 (v0) au lieu de Bech32m : refusée.
    good = make_nu1(seed=7)
    assert zc.bech32m_checksum_ok(good, "nu")
    assert not zc.bech32m_checksum_ok(good, "zs")
