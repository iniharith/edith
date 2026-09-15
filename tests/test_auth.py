from pathlib import Path

from edith.auth import load_or_create_token


def test_api_token_is_dpapi_encrypted_and_stable(tmp_path: Path) -> None:
    token = load_or_create_token(tmp_path)
    assert load_or_create_token(tmp_path) == token
    assert not (tmp_path / "api-token").exists()
    protected = (tmp_path / "api-token.dpapi").read_bytes()
    assert token.encode("ascii") not in protected


def test_plaintext_api_token_is_migrated(tmp_path: Path) -> None:
    original = "a" * 40
    (tmp_path / "api-token").write_text(original, encoding="ascii")
    assert load_or_create_token(tmp_path) == original
    assert not (tmp_path / "api-token").exists()
    assert (tmp_path / "api-token.dpapi").is_file()
