import runpy

import httpx
import pytest
from pydantic import SecretStr

from netops.config import ROOT, Settings

probe_auth = runpy.run_path(str(ROOT / "scripts/check_model.py"))["probe_auth"]


@pytest.mark.parametrize(
    "status,models,expected",
    [
        (200, ["deepseek-flash"], 0),
        (200, ["another-model"], 2),
        (401, [], 2),
        (402, [], 2),
    ],
)
def test_auth_probe_uses_models_without_exposing_credentials(status, models, expected, capsys):
    cfg = Settings(_env_file=None, model_mode="openai", model_api_key=SecretStr("probe-secret-do-not-print"))
    requests = []

    def handler(request):
        requests.append(request)
        assert request.method == "GET" and request.url.path == "/models"
        assert request.headers["Authorization"] == "Bearer probe-secret-do-not-print"
        return httpx.Response(
            status,
            json={"data": [{"id": x} for x in models], "error": {"message": "probe-secret-do-not-print"}},
        )

    assert probe_auth(cfg, transport=httpx.MockTransport(handler)) == expected
    output = capsys.readouterr().out
    assert "probe-secret" not in output and len(requests) == 1
    assert str(status) in output


def test_probe_network_failure_does_not_print_exception_or_key(capsys):
    cfg = Settings(_env_file=None, model_api_key=SecretStr("probe-secret-do-not-print"))

    def handler(request):
        raise httpx.ReadTimeout("probe-secret-do-not-print", request=request)

    assert probe_auth(cfg, transport=httpx.MockTransport(handler)) == 2
    assert "probe-secret" not in capsys.readouterr().out
