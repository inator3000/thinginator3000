from app.main import app

# Operations whose success answers no body, each with why. Any other success
# declared without content still fails.
BODYLESS_SUCCESS = {
    "POST /api/auth/oidc/{slug}/backchannel-logout": (
        "the provider is answered an empty 200, as OpenID Connect Back-Channel Logout asks"
    ),
}


def test_shared_system_and_security_contracts_are_exposed():
    schema = app.openapi()
    assert str(app.url_path_for("readiness")) == "/api/ready"
    assert "/api/health" in schema["paths"]
    assert "/api/version" in schema["paths"]
    assert schema["components"]["securitySchemes"]["HTTPBearer"] == {
        "type": "http",
        "scheme": "bearer",
    }
    assert schema["paths"]["/api/workspaces"]["get"]["security"] == [{"HTTPBearer": []}]


def test_success_responses_have_typed_schemas():
    schema = app.openapi()
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            responses = operation["responses"]
            # No content, or only a redirect (single sign-on's start and callback): no body.
            # A 304 next to a 200 (photos) still has its 200 checked.
            redirect_only = not ({"200", "201"} & responses.keys()) and any(
                code.startswith("3") for code in responses
            )
            if "204" in responses or redirect_only:
                continue
            success = responses.get("200") or responses.get("201")
            assert success is not None, f"{method.upper()} {path} has no success response"
            if "content" not in success and f"{method.upper()} {path}" in BODYLESS_SUCCESS:
                continue
            content = success["content"]
            # A download describes its bytes under their media types instead.
            response_schema = content.get("application/json", next(iter(content.values())))[
                "schema"
            ]
            assert response_schema, f"{method.upper()} {path} has an empty response schema"
