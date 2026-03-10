"""Tests for Meta OAuth auth API: GET /api/auth/meta and GET /api/auth/meta/callback.
Run from backend: python -m tests.test_auth_meta
"""
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

# Same shape as real Meta callback URL (e.g. from ngrok); fragment #_=_ is not sent to server.
META_CALLBACK_STATE = "c6cff921-c6e5-46be-a03c-2df3e299b30f"
META_CALLBACK_CODE = (
    "AQDpNmbVYC7un6VP5F_jIKJK72jXy7v5ZHrz6c7l4pVTdRucFnv5dDcueNg7mtGktGR4SPwxxMwACCIBEblZN7e8lt7_DT4TUyaAOTUKf_pRF3BptD0BQZqN7AuiGAswtnIBZokqZi6Uv9DgTtEDx_vCp-EHEQO7FAdATfogdoPSLkF1w5f3aPkKXkYCL8ZwgJ4x15h-NIJsSEJLT-01Ng7Zr4gyH7D2xsfEEY_Wl-s-Q8R-W5q-IaPRbpIUX4tEH9ZhXfe0GRUZv-G7KCZy_dmOrnQLhL_cozXQhoHfA-qDTHmJfSADEivKwY7Iov7MEgGo3oBtPxYSAOmrXsJtIUrWt9VHMlJzY-KdkDSep3KHcVdV_pVTsa9xUJeBeTYqdeQMAxfA30VIqBFKIpmJSjUpX-GzXPjxwb8KdTV8zrJRAfWJpac4qXHuw8Z3hix0J-1rPD_r2SVQRnJCGwJbrasP"
)


def test_auth_meta_returns_json_with_redirect_url():
    """GET /api/auth/meta returns 200 and JSON with redirect_url to Facebook OAuth."""
    r = client.get("/api/auth/meta")
    assert r.status_code == 200
    data = r.json()
    assert "redirect_url" in data
    url = data["redirect_url"]
    assert "facebook.com" in url
    assert "dialog/oauth" in url
    assert "client_id=" in url
    assert "redirect_uri=" in url
    assert "scope=" in url
    assert "response_type=code" in url
    assert "ads_management" in url


def test_auth_meta_redirect_param_returns_302():
    """GET /api/auth/meta?redirect=1 returns 302 redirect to Facebook."""
    r = client.get("/api/auth/meta", params={"redirect": True}, follow_redirects=False)
    assert r.status_code == 302
    assert "Location" in r.headers
    assert "facebook.com" in r.headers["Location"]
    assert "dialog/oauth" in r.headers["Location"]


def test_auth_meta_custom_redirect_uri():
    """GET /api/auth/meta?redirect_uri=... uses that URI in the OAuth URL."""
    custom = "https://example.com/oauth/callback"
    r = client.get("/api/auth/meta", params={"redirect_uri": custom})
    assert r.status_code == 200
    data = r.json()
    assert custom in data["redirect_url"] or "example.com" in data["redirect_url"]


def test_auth_meta_callback_missing_code_returns_422():
    """GET /api/auth/meta/callback without code returns 422."""
    r = client.get("/api/auth/meta/callback")
    assert r.status_code == 422


@patch("app.api.auth.get_long_lived_token")
@patch("app.api.auth.exchange_code_for_token")
def test_auth_meta_callback_with_real_url_shape_mocked(exchange_mock, long_lived_mock):
    """GET /api/auth/meta/callback?code=...&state=... (same shape as real Meta redirect) with mocked Meta API.
    Uses code/state from a real callback URL; state is a client UUID. If that client does not exist, expect 400."""
    exchange_mock.return_value = {"access_token": "short_lived"}
    long_lived_mock.return_value = {"access_token": "long_lived_token", "expires_in": 5184000}
    r = client.get(
        "/api/auth/meta/callback",
        params={"code": META_CALLBACK_CODE, "state": META_CALLBACK_STATE},
    )
    # Client c6cff921-... may not exist in test DB: then 400; if it exists, 200
    assert r.status_code in (200, 400)
    if r.status_code == 400:
        assert "client not found" in r.json().get("detail", "").lower() or "not found" in r.json().get("detail", "").lower()
    else:
        data = r.json()
        assert data.get("message") and "client" in data.get("message", "").lower()
        assert data.get("client_id") == META_CALLBACK_STATE


@patch("app.api.auth.get_long_lived_token")
@patch("app.api.auth.exchange_code_for_token")
def test_auth_meta_callback_success_with_client_mocked(exchange_mock, long_lived_mock):
    """Create a client, then GET callback with code and state=matching client_id (mocked Meta). Expect 200."""
    exchange_mock.return_value = {"access_token": "short_lived"}
    long_lived_mock.return_value = {"access_token": "long_lived_token", "expires_in": 5184000}
    create = client.post("/api/clients", json={"name": "Meta callback test client", "email": "meta-callback-test@example.com"})
    assert create.status_code in (200, 201), create.text
    client_id = create.json()["id"]
    r = client.get(
        "/api/auth/meta/callback",
        params={"code": "any_code_when_mocked", "state": client_id},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert "Meta account connected for client" in data.get("message", "")
    assert str(data.get("client_id")) == str(client_id)


@patch("app.api.auth.fetch_partner_business_and_page")
@patch("app.api.auth.get_long_lived_token")
@patch("app.api.auth.exchange_code_for_token")
def test_auth_meta_callback_partner_flow_sets_business_id(exchange_mock, long_lived_mock, fetch_partner_mock):
    """Partner OAuth (no state): callback exchanges code, fetches business_id/page_id from Meta, stores them."""
    exchange_mock.return_value = {"access_token": "short_lived"}
    long_lived_mock.return_value = {"access_token": "long_lived_token", "expires_in": 5184000}
    fetch_partner_mock.return_value = ("123456789", "987654321")
    r = client.get(
        "/api/auth/meta/callback",
        params={"code": "partner_code_no_state"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert "Partner Meta account connected" in data.get("message", "")
    fetch_partner_mock.assert_called_once()
    # Partner row should have business_id and page_id set (verify via DB or status)
    from app.db.session import SessionLocal
    from app.db.models import MetaAuthorization
    db = SessionLocal()
    try:
        row = db.query(MetaAuthorization).filter(MetaAuthorization.client_id.is_(None)).order_by(MetaAuthorization.token_expiry.desc()).first()
        assert row is not None
        assert row.business_id == "123456789"
        assert row.page_id == "987654321"
    finally:
        db.close()


if __name__ == "__main__":
    import sys

    tests = [
        test_auth_meta_returns_json_with_redirect_url,
        test_auth_meta_redirect_param_returns_302,
        test_auth_meta_custom_redirect_uri,
        test_auth_meta_callback_missing_code_returns_422,
        test_auth_meta_callback_with_real_url_shape_mocked,
        test_auth_meta_callback_success_with_client_mocked,
        test_auth_meta_callback_partner_flow_sets_business_id,
    ]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS: {t.__name__}")
        except AssertionError as e:
            print(f"FAIL: {t.__name__} — {e}")
            failed += 1
    sys.exit(1 if failed else 0)
