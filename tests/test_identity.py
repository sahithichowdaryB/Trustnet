import stat

from trustnet.identity import Identity, agent_id, signature_is_valid


def test_id_is_the_fingerprint_of_the_public_key():
    identity = Identity.new()
    assert identity.agent_id == agent_id(identity.public_key_hex)
    assert identity.agent_id != Identity.new().agent_id


def test_signature_only_fits_the_same_key_and_data():
    identity = Identity.new()
    signature = identity.sign(b"hello")
    assert signature_is_valid(identity.public_key_hex, signature, b"hello")
    assert not signature_is_valid(identity.public_key_hex, signature, b"hellO")
    assert not signature_is_valid(Identity.new().public_key_hex, signature, b"hello")
    assert not signature_is_valid(identity.public_key_hex, "not hex", b"hello")


def test_key_is_saved_and_loaded_again(tmp_path):
    first = Identity.load_or_create("store", tmp_path / "keys")
    second = Identity.load_or_create("store", tmp_path / "keys")
    assert first.agent_id == second.agent_id


def test_key_file_is_readable_by_owner_only(tmp_path):
    Identity.load_or_create("store", tmp_path / "keys")
    mode = (tmp_path / "keys" / "store.pem").stat().st_mode
    assert stat.S_IMODE(mode) == 0o600


def test_printing_an_identity_shows_only_the_id():
    identity = Identity.new()
    assert repr(identity) == f"Identity({identity.agent_id})"
