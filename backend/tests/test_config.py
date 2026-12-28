import pytest

from app.config import ConfigError, load_settings, normalize_origin


def test_origins_are_normalized(env):
    settings = load_settings(env)
    assert settings.allowed_origins == {"https://game.example", "http://localhost:3000"}


@pytest.mark.parametrize(
    "raw", ["*", "https://*.vercel.app", "game.example", "https://a.b/path", "ftp://a.b", "https://a:x"]
)
def test_bad_origins_rejected(env, raw):
    assert normalize_origin(raw) is None
    with pytest.raises(ConfigError):
        load_settings({**env, "ALLOWED_ORIGINS": raw})


def test_all_problems_reported_at_once():
    with pytest.raises(ConfigError) as err:
        load_settings({})
    text = str(err.value)
    for name in ("SERVER_PORT", "DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD",
                 "ALLOWED_ORIGINS", "SERVER_SECRET"):
        assert name in text


def test_short_secret_rejected(env):
    with pytest.raises(ConfigError, match="SERVER_SECRET"):
        load_settings({**env, "SERVER_SECRET": "short"})


def test_ssl_needs_both_files(env, tmp_path):
    cert = tmp_path / "c.pem"
    cert.write_text("x")
    with pytest.raises(ConfigError, match="только вместе"):
        load_settings({**env, "SSL_CERTFILE": str(cert)})


def test_secrets_not_in_repr(env):
    text = repr(load_settings(env))
    assert env["DB_PASSWORD"] not in text and env["SERVER_SECRET"] not in text
