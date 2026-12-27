from trustnet.identity import Identity
from trustnet.storage import Store


def test_nonce_can_be_used_once_per_sender(store):
    assert store.use_nonce("a", "n1")
    assert not store.use_nonce("a", "n1")
    assert store.use_nonce("b", "n1")


def test_used_nonces_survive_a_restart(tmp_path):
    first = Store(tmp_path / "net.db")
    first.use_nonce("a", "n1")
    first.close()
    second = Store(tmp_path / "net.db")
    assert not second.use_nonce("a", "n1")
    second.close()


def test_log_keeps_who_what_and_why(store):
    store.add_log("network", "rejected a message", "bad signature")
    assert store.read_log() == [("network", "rejected a message", "bad signature")]


def test_private_key_is_not_in_the_database(tmp_path):
    identity = Identity.load_or_create("store", tmp_path / "keys")
    store = Store(tmp_path / "net.db")
    store.add_agent("Store", identity.public_key_hex)
    store.close()

    database = (tmp_path / "net.db").read_bytes()
    pem_secret = (tmp_path / "keys" / "store.pem").read_bytes().splitlines()[1]
    assert identity.public_key_hex.encode() in database  # sanity check
    assert b"PRIVATE KEY" not in database
    assert pem_secret not in database
