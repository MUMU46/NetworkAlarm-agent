"""Check local configuration; --probe additionally tests DeepSeek authentication."""

import argparse
import json

import httpx

from netops.agent.model import OpenAIModel
from netops.config import settings


def probe_auth(cfg, *, transport=None):
    if cfg.model_base_url not in {"https://api.deepseek.com", "https://api.deepseek.com/v1"}:
        print("认证检查只支持官方 DeepSeek 端点，未发送请求。")
        return 2
    result = {"probe": "GET /models", "model": cfg.model_name, "real_model_acceptance": "NOT_RUN"}
    try:
        with httpx.Client(timeout=20, trust_env=False, transport=transport) as client:
            response = client.get(
                cfg.model_base_url + "/models",
                headers={
                    "Authorization": "Bearer " + cfg.model_api_key.get_secret_value(),
                },
            )
        result["http_status"] = response.status_code
        if response.status_code == 200:
            body = response.json()
            models = body.get("data") if isinstance(body, dict) else None
            if not isinstance(models, list):
                raise ValueError("Invalid model-list response")
            found = any(isinstance(m, dict) and m.get("id") == cfg.model_name for m in models)
            result.update(authentication="PASSED", configured_model_listed=found)
            print(json.dumps(result, ensure_ascii=False))
            print(
                "认证通过，模型调用和诊断效果仍需单独验证。"
                if found
                else "认证通过，但列表未包含配置的模型，请核对 MODEL_NAME。"
            )
            return 0 if found else 2
        result["authentication"] = "FAILED" if response.status_code == 401 else "NOT_CONFIRMED"
        print(json.dumps(result, ensure_ascii=False))
        messages = {
            401: "DeepSeek 拒绝当前 API Key。请在官方开放平台创建或核对 Key，更新本机 .env 的 MODEL_API_KEY 后重启服务；切换场景不能解决认证错误。",
            402: "DeepSeek 返回余额不足，请检查开放平台账户余额。",
            403: "DeepSeek 拒绝访问，请核对账户和 API 访问权限。",
        }
        print(messages.get(response.status_code, "模型列表请求失败，请检查服务状态和连接配置。"))
    except (httpx.HTTPError, ValueError):
        # Do not print exception strings, response bodies or masked-key fragments.
        print("认证检查未完成：网络或响应格式异常。未输出密钥或提供商响应正文。")
    return 2


def main(*, probe=False):
    cfg = settings()
    configured = bool(cfg.model_api_key.get_secret_value().strip())
    print(
        json.dumps(
            {
                "active_mode": cfg.model_mode,
                "base_url": cfg.model_base_url,
                "model": cfg.model_name,
                "api_key": "configured" if configured else "missing",
                "output": "json_object + local Pydantic validation",
                "thinking": cfg.model_thinking,
                "request_timeout_seconds": cfg.model_timeout_seconds,
                "request_attempts": cfg.model_request_attempts,
                "max_output_tokens": cfg.model_max_tokens,
                "max_run_calls": cfg.max_model_calls,
                "external_requests_sent": 0,
                "authentication": "NOT_CHECKED",
                "real_model_acceptance": "NOT_RUN",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not configured:
        print("请在项目 .env 填写 MODEL_API_KEY，并设置 MODEL_MODE=openai，再通过 stop/start 重启服务。")
        return 2
    OpenAIModel(cfg)
    if cfg.model_mode != "openai":
        print("Key 已配置，但当前仍为 Fake 模式；真实验收前需显式切换 MODEL_MODE=openai。")
        return 2
    if probe:
        return probe_auth(cfg)
    print("本地配置格式通过，尚未验证 Key 有效性；可加 --probe 进行在线认证检查。")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--probe", action="store_true", help="向官方 /models 发送一次认证检查，不生成模型内容"
    )
    raise SystemExit(main(probe=parser.parse_args().probe))
