from knowledge_core.main import create_app


def test_openapi_contains_system_contract() -> None:
    schema = create_app().openapi()

    assert schema["info"]["title"] == "knowledge-core API"
    assert schema["paths"]["/api/v1/health"]["get"]["operationId"] == "getHealth"
    assert schema["paths"]["/api/v1/readiness"]["get"]["operationId"] == "getReadiness"
    assert "/api/v1/imports" in schema["paths"]
    assert "/api/v1/jobs/{job_id}" in schema["paths"]
    assert "/api/v1/jobs/{job_id}/attempts" in schema["paths"]
    assert "/api/v1/jobs/{job_id}/retry" in schema["paths"]
    assert "/api/v1/documents" in schema["paths"]
    assert "/api/v1/documents/{document_id}/classification" in schema["paths"]
    assert "/api/v1/documents/{document_id}/versions" in schema["paths"]
    assert "/api/v1/documents/{document_id}/lifecycle" in schema["paths"]
    assert "/api/v1/documents/{document_id}/archive" in schema["paths"]
    assert "/api/v1/documents/{document_id}/restore" in schema["paths"]
    assert "/api/v1/documents/{document_id}/classification/confirm" in schema["paths"]
    assert "/api/v1/subjects" in schema["paths"]
