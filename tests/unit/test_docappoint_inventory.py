from tools.docappoint_inventory import (
    ROLE_CREDENTIALS,
    build_openapi,
    is_safe_navigation_control,
    json_shape,
    role_capture_status,
    safe_crawl_path,
    safe_url,
    sanitize_dom_attribute,
    validate_path,
)


def test_safe_url_redacts_query_values_and_normalizes_identifiers():
    url = (
        "https://test-docappoint.techxmx.com/user/"
        "123e4567-e89b-12d3-a456-426614174000?token=secret&patientId=42"
    )

    sanitized = safe_url(url)

    assert "secret" not in sanitized
    assert "123e4567" not in sanitized
    assert sanitized == (
        "test-docappoint.techxmx.com/user/{id}"
        "?patientId=<redacted>&token=<redacted>"
    )


def test_safe_url_redacts_name_slugs_before_dynamic_ids():
    sanitized = safe_url(
        "https://docappoint-git-staging-tech-x.vercel.app/juan-perez/42",
        redact_name_slugs=True,
    )

    assert sanitized == "docappoint-git-staging-tech-x.vercel.app/{slug}/{id}"


def test_dom_attributes_redact_email_phone_and_uuid_values():
    sanitized = sanitize_dom_attribute(
        "Contact qa@example.test or +1 (555) 123-4567, id "
        "123e4567-e89b-12d3-a456-426614174000"
    )

    assert sanitized is not None
    assert "qa@example.test" not in sanitized
    assert "555" not in sanitized
    assert "123e4567" not in sanitized


def test_json_shape_preserves_schema_without_payload_values():
    shape = json_shape(
        {
            "patient": {"email": "patient@example.test"},
            "active": True,
            "appointments": [{"date": "2026-11-18", "count": 2}],
        }
    )
    serialized = str(shape)

    assert "patient@example.test" not in serialized
    assert "2026-11-18" not in serialized
    assert shape["properties"]["patient"]["properties"]["email"] == {
        "type": "string"
    }
    assert shape["properties"]["active"] == {"type": "boolean"}


def test_json_shape_merges_array_objects_and_redacts_dynamic_keys():
    shape = json_shape(
        [
            {"id": 1, "state": "pending"},
            {"id": 2, "message": "dummy content"},
        ]
    )

    assert shape["items"]["type"] == "object"
    assert set(shape["items"]["properties"]) == {"id", "message", "state"}
    assert "dummy content" not in str(shape)


def test_validate_path_rejects_external_and_traversal_paths():
    for path in ("https://example.test/", "//example.test/", "/../admin", "/login?token=x"):
        try:
            validate_path(path)
        except ValueError:
            continue
        raise AssertionError(f"Unsafe route was accepted: {path}")


def test_role_route_discovery_stays_same_origin_and_skips_mutating_routes():
    host = "docappoint-git-staging-tech-x.vercel.app"

    assert safe_crawl_path(f"https://{host}/appointments?patientId=42", host) == "/appointments"
    assert safe_crawl_path(f"https://{host}/logout", host) is None
    assert safe_crawl_path("https://example.test/admin", host) is None
    assert ROLE_CREDENTIALS["assistant"] == (
        "DOCA_ASISTENTE_EMAIL",
        "DOCA_ASISTENTE_PASSWORD",
    )


def test_navigation_control_allowlist_rejects_business_actions_and_forms():
    assert is_safe_navigation_control("Agenda", None, "button", False)
    assert is_safe_navigation_control("Servicios", "tab", "button", False)
    assert not is_safe_navigation_control("Agendar cita", None, "button", False)
    assert not is_safe_navigation_control("Asociar doctor", None, "button", False)
    assert not is_safe_navigation_control("Guardar", None, "submit", False)
    assert not is_safe_navigation_control("Citas", None, "button", True)


def test_role_capture_is_partial_when_navigation_controls_time_out():
    assert role_capture_status(0, 0) == "captured"
    assert role_capture_status(1, 0) == "partial"
    assert role_capture_status(0, 1) == "partial"


def test_openapi_marks_observed_contract_as_partial():
    document = build_openapi(
        [
            {
                "host": "test-docappoint.techxmx.com",
                "method": "POST",
                "path": "/login",
                "request_schemas": [{"type": "object", "properties": {"email": {"type": "string"}}}],
                "response_schemas": {
                    "200": [{"type": "object", "properties": {"ok": {"type": "boolean"}}}]
                },
                "response_statuses": [200],
            }
        ],
        ["https://test-docappoint.techxmx.com"],
    )

    operation = document["paths"]["/login"]["post"]
    assert "partial" in document["info"]["description"]
    assert operation["x-observed-host"] == "test-docappoint.techxmx.com"
    assert operation["responses"]["200"]["description"] == "Observed response"
    assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}},
    }


def test_openapi_omits_requests_blocked_before_the_server_response():
    document = build_openapi(
        [
            {
                "host": "test-docappoint.techxmx.com",
                "method": "POST",
                "path": "/patient-turnos",
                "request_schemas": [{"type": "object", "properties": {}}],
                "response_schemas": {},
                "response_statuses": [],
                "blocked_before_send": True,
            }
        ],
        ["https://test-docappoint.techxmx.com"],
    )

    assert document["paths"] == {}
