import os
from urllib.parse import urlsplit

import pytest
import requests
from dotenv import load_dotenv

load_dotenv()

pytestmark = [pytest.mark.api, pytest.mark.priority_high]

API_URL = os.getenv("DOCA_API_URL", "").rstrip("/")
RUN_AFTER_FIX = "DOCA_SUBSCRIBED_CUSTOMERS_REMOVAL_VERIFIED"
ROLE_CREDENTIALS = {
    "doctor": ("DOCA_DOCTOR_EMAIL", "DOCA_DOCTOR_PASSWORD"),
    "admin": ("DOCA_ADMIN_EMAIL", "DOCA_ADMIN_PASSWORD"),
}
PATH_VARIANTS = (
    "/stripe/subscribed-customers",
    "/stripe/subscribed-customers/",
    "/stripe/subscribed-customers?x=1",
)
EXPECTED_BODY = {
    "ok": False,
    "error": "Not Found",
    "path": "/stripe/subscribed-customers",
}


def _require_verified_staging_fix() -> str:
    if os.getenv(RUN_AFTER_FIX) != "true":
        pytest.skip(
            f"Set {RUN_AFTER_FIX}=true only after the backend fix is deployed to staging."
        )

    if not API_URL:
        pytest.fail("DOCA_API_URL is not configured.")

    hostname = (urlsplit(API_URL).hostname or "").lower()
    if not ("test" in hostname or "staging" in hostname):
        pytest.fail("This regression test is restricted to a staging/test API host.")
    return API_URL


def _login_token(api_url: str, role: str) -> str:
    email_name, password_name = ROLE_CREDENTIALS[role]
    email = os.getenv(email_name)
    password = os.getenv(password_name)
    if not email or not password:
        pytest.fail(f"Credentials for the {role} test account are not configured.")

    response = requests.post(
        f"{api_url}/login",
        json={"email": email, "password": password},
        timeout=20,
    )
    try:
        if response.status_code not in {200, 201}:
            pytest.fail(f"Login for the {role} test account failed.")
        try:
            data = response.json()
        except requests.exceptions.JSONDecodeError:
            pytest.fail(f"Login for the {role} test account returned invalid JSON.")
        if not isinstance(data, dict):
            pytest.fail(f"Login for the {role} test account returned an invalid shape.")
        nested_data = data.get("data")
        token = data.get("token")
        if not token and isinstance(nested_data, dict):
            token = nested_data.get("token")
        if not token:
            pytest.fail(f"Login for the {role} test account returned no token.")
        return token
    finally:
        response.close()


@pytest.mark.parametrize("role", ("anonymous", "doctor", "admin"))
def test_subscribed_customers_route_is_removed_for_every_role(role: str):
    api_url = _require_verified_staging_fix()
    headers = {}
    if role != "anonymous":
        headers["Authorization"] = f"Bearer {_login_token(api_url, role)}"

    variant_names = ("base", "trailing_slash", "query")
    mismatches = []
    for variant, path in zip(variant_names, PATH_VARIANTS):
        response = requests.get(
            f"{api_url}{path}",
            headers=headers,
            timeout=20,
            allow_redirects=False,
            stream=True,
        )
        try:
            if response.status_code != 404:
                pytest.fail(
                    f"{role} request to a removed Stripe route variant returned "
                    f"HTTP {response.status_code}; response body was not read."
                )
            try:
                response_body = response.json()
            except requests.exceptions.JSONDecodeError:
                pytest.fail(
                    f"{role} request to a removed Stripe route variant returned "
                    "a non-JSON 404 body."
                )
            if variant == "base":
                body_matches = response_body == EXPECTED_BODY
            elif isinstance(response_body, dict):
                body_matches = isinstance(response_body.get("path"), str) and {
                    key: value for key, value in response_body.items() if key != "path"
                } == {
                    key: value for key, value in EXPECTED_BODY.items() if key != "path"
                }
            else:
                body_matches = False

            if not body_matches:
                mismatches.append(
                    f"{variant}(body_matches={body_matches})"
                )
        finally:
            response.close()

    if mismatches:
        pytest.fail(
            f"{role} received HTTP 404 for every variant, but these bodies differ "
            f"from the expected canonical body: {', '.join(mismatches)}. "
            "Response values were not logged."
        )
