from src.infrastructure.ws_client import BinanceStreamClient


def test_ws_client_parses_valid_message() -> None:
    """Корректный пакет Binance miniTicker успешно валидируется."""
    client = BinanceStreamClient(ws_url="wss://example.com")
    raw = '{"stream":"ethusdt@miniTicker","data":{"s":"ETHUSDT","c":"3150.50","E":1700000000000}}'
    parsed = client._parse_message(raw)

    assert parsed is not None
    assert parsed.symbol == "ETHUSDT"
    assert parsed.price == 3150.50


def test_ws_client_rejects_malformed_and_oversized() -> None:
    """Битый JSON, отрицательная цена и слишком большие пакеты безопасно отбрасываются."""
    client = BinanceStreamClient(ws_url="wss://example.com", max_payload_bytes=128)

    assert client._parse_message("{broken_json") is None
    assert client._parse_message('{"stream":"s","data":{"s":"ETHUSDT","c":"-10","E":1}}') is None
    assert client._parse_message("x" * 200) is None
    assert client._parse_message(b"x" * 200) is None

