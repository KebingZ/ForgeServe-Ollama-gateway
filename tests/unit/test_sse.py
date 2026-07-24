from forgeserve.api.sse import encode_sse


def test_sse_encoding_preserves_unicode_and_frame_boundary() -> None:
    frame = encode_sse(
        event="token",
        data={"token": "你好"},
        event_id="evt_1",
    ).decode()
    assert frame.startswith("id: evt_1\nevent: token\n")
    assert 'data: {"token":"你好"}' in frame
    assert frame.endswith("\n\n")
