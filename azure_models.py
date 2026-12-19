"""Azure model responses using a session connection or existing app settings."""
import os
from urllib.parse import urlsplit
import streamlit as st
from openai import AzureOpenAI, OpenAI

def setting(name, default=""):
    if name in os.environ:
        return os.environ[name]
    try:
        return st.secrets.get(name, default)
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return default

def connection():
    return st.session_state.get("azure_connection", dict(endpoint="", key="", version="", sol="", astra=""))

def validate_endpoint(endpoint):
    parsed = urlsplit(endpoint.strip())
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Enter the HTTPS endpoint from your Azure resource.")
    path = parsed.path.rstrip("/")
    if path not in ("", "/openai/v1"):
        raise ValueError("Use the Azure resource endpoint or its /openai/v1/ URL.")
    return parsed.scheme + "://" + parsed.netloc + path

def deployments():
    config = connection()
    return {label: config[key] for label, key in (
        ("GPT 6 Sol", "sol"), ("GPT Astra", "astra"),
    ) if config.get(key) and config.get("endpoint") and config.get("key")}

def response_input(messages):
    """Translate chat-style workspace messages to Responses API input items."""
    converted = []
    for message in messages:
        content = message["content"]
        if isinstance(content, list):
            parts = []
            for part in content:
                if part["type"] == "text":
                    parts.append({"type": "input_text", "text": part["text"]})
                elif part["type"] == "image_url":
                    parts.append({"type": "input_image", "image_url": part["image_url"]["url"]})
            content = parts
        converted.append({"role": message["role"], "content": content})
    return converted

def explain_error(exc):
    import re
    status = getattr(exc, "status_code", None)
    if status != 400:
        return "Azure request failed (" + type(exc).__name__ + "). Check the connection and deployment."
    body = getattr(exc, "body", {}) or {}
    if isinstance(body, dict):
        body = body.get("error", body)
    if not isinstance(body, dict):
        body = {}
    code = str(body.get("code") or "")
    param = str(body.get("param") or "")
    code = re.sub(r"[^a-zA-Z0-9_.-]", "", code)[:60]
    param = re.sub(r"[^a-zA-Z0-9_.\[\]-]", "", param)[:80]
    detail = ", ".join(x for x in (code, param) if x)
    return "Azure rejected the request (HTTP 400" + (", " + detail if detail else "") + "). Check the model, input files and thinking effort."

def respond(deployment, messages, effort, usage_callback, attachments, generated):
    import json
    from workspace_tools import TOOLS, execute
    config = connection()
    endpoint = validate_endpoint(config["endpoint"])
    if endpoint.endswith("/openai/v1") or not config.get("version"):
        base = endpoint if endpoint.endswith("/openai/v1") else endpoint + "/openai/v1"
        client = OpenAI(base_url=base + "/", api_key=config["key"], max_retries=0, timeout=120)
    else:
        client = AzureOpenAI(azure_endpoint=endpoint, api_version=config["version"],
                             api_key=config["key"], max_retries=0, timeout=120)
    tools = [{"type": "function", **tool["function"], "strict": False} for tool in TOOLS]
    conversation = response_input(messages)
    for _ in range(6):
        kwargs = dict(model=deployment, input=conversation, tools=tools, stream=True,
                      store=False, include=["reasoning.encrypted_content"], max_output_tokens=8192)
        if effort != "Model default":
            kwargs["reasoning"] = {"effort": effort.lower()}
        completed = None
        with client.responses.create(**kwargs) as stream:
            for event in stream:
                if event.type == "response.output_text.delta":
                    yield event.delta
                elif event.type == "response.completed":
                    completed = event.response
                elif event.type == "response.incomplete":
                    raise RuntimeError("The response reached its output limit. Try a shorter request.")
                elif event.type in ("response.failed", "error"):
                    raise RuntimeError("Azure could not complete the response.")
        if completed is None:
            raise RuntimeError("The response stream ended before completion.")
        if completed.usage:
            usage_callback(completed.usage.input_tokens, completed.usage.output_tokens)
        calls = [item for item in completed.output if item.type == "function_call"]
        if not calls:
            return
        # Replay every output item, including opaque reasoning items, in order.
        conversation.extend(item.model_dump(exclude_none=True) for item in completed.output)
        for call in calls:
            try:
                result = execute(call.name, call.arguments, attachments, generated)
            except Exception as exc:
                result = {"error": str(exc)}
            conversation.append({"type": "function_call_output", "call_id": call.call_id,
                                 "output": json.dumps(result, default=str)})
    yield "\nThe workspace tool limit was reached. Please continue in another message."
