from forgeserve.auth.api_keys import display_prefix, generate_api_key, hash_api_key


def test_generated_keys_are_high_entropy_and_not_stored_raw() -> None:
    first = generate_api_key()
    second = generate_api_key()
    assert first.startswith("fs_live_")
    assert len(first) >= 40
    assert first != second
    assert len(hash_api_key(first)) == 64
    assert first not in hash_api_key(first)
    assert first.startswith(display_prefix(first))
