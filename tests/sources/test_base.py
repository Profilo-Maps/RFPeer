import json
import time
import responses
from rfpeer.sources.base import BaseClient


@responses.activate
def test_get_json_success():
    """Test successful GET request returning JSON."""
    responses.add(
        responses.GET,
        "http://api.example.com/endpoint",
        json={"data": "value"},
        status=200,
    )

    client = BaseClient("http://api.example.com")
    result = client.get_json("/endpoint")

    assert result == {"data": "value"}


@responses.activate
def test_get_json_retry_on_500():
    """Test retry logic: fails on first two attempts, succeeds on third."""
    responses.add(
        responses.GET,
        "http://api.example.com/endpoint",
        json={"error": "server error"},
        status=500,
    )
    responses.add(
        responses.GET,
        "http://api.example.com/endpoint",
        json={"error": "server error"},
        status=500,
    )
    responses.add(
        responses.GET,
        "http://api.example.com/endpoint",
        json={"data": "success"},
        status=200,
    )

    client = BaseClient("http://api.example.com", rate_limit_delay=0, retry_backoff=0)
    result = client.get_json("/endpoint")

    assert result == {"data": "success"}
    assert len(responses.calls) == 3


@responses.activate
def test_get_json_all_retries_fail():
    """Test that None is returned after max retries are exhausted."""
    for _ in range(4):  # max_retries=3 means 4 total attempts
        responses.add(
            responses.GET,
            "http://api.example.com/endpoint",
            json={"error": "server error"},
            status=500,
        )

    client = BaseClient("http://api.example.com", rate_limit_delay=0, retry_backoff=0, max_retries=3)
    result = client.get_json("/endpoint")

    assert result is None
    assert len(responses.calls) == 4


@responses.activate
def test_get_json_with_params():
    """Test that query parameters are passed correctly."""
    responses.add(
        responses.GET,
        "http://api.example.com/endpoint?key=value&page=1",
        json={"result": "ok"},
        status=200,
    )

    client = BaseClient("http://api.example.com")
    result = client.get_json("/endpoint", params={"key": "value", "page": 1})

    assert result == {"result": "ok"}
    assert "key=value" in responses.calls[0].request.url
    assert "page=1" in responses.calls[0].request.url


@responses.activate
def test_get_json_with_headers():
    """Test that custom headers are included in request."""
    responses.add(
        responses.GET,
        "http://api.example.com/endpoint",
        json={"data": "value"},
        status=200,
    )

    client = BaseClient(
        "http://api.example.com",
        headers={"Authorization": "Bearer token123", "Custom": "HeaderValue"}
    )
    result = client.get_json("/endpoint")

    assert result == {"data": "value"}
    assert responses.calls[0].request.headers["Authorization"] == "Bearer token123"
    assert responses.calls[0].request.headers["Custom"] == "HeaderValue"


@responses.activate
def test_post_json_success():
    """Test successful POST request with JSON body."""
    responses.add(
        responses.POST,
        "http://api.example.com/endpoint",
        json={"created": True, "id": 42},
        status=200,
    )

    client = BaseClient("http://api.example.com")
    result = client.post_json("/endpoint", json_body={"name": "test", "value": 123})

    assert result == {"created": True, "id": 42}
    assert len(responses.calls) == 1
    request_body = json.loads(responses.calls[0].request.body)
    assert request_body == {"name": "test", "value": 123}
