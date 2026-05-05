from orderbook_trading.config import load_binance_credentials


def test_load_binance_credentials_from_env_file(tmp_path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text(
        "BINANCE_TESTNET_API_KEY=test-key\nBINANCE_TESTNET_API_SECRET=test-secret\n",
        encoding="utf-8",
    )

    credentials = load_binance_credentials(testnet=True, env_path=env_path)

    assert credentials.api_key == "test-key"
    assert credentials.api_secret == "test-secret"
    assert credentials.testnet is True
