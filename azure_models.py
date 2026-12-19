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

def respond(deployment, messages, effort, usage_callback, attachments, generated):
    from workspace_tools import TOOLS, execute
    config = connection()
    endpoint = validate_endpoint(config["endpoint"])
    if endpoint.endswith("/openai/v1") or not config.get("version"):
        base = endpoint if endpoint.endswith("/openai/v1") else endpoint + "/openai/v1"
        client = OpenAI(base_url=base + "/", api_key=config["key"], max_retries=0, timeout=120)
    else:
        client = AzureOpenAI(azure_endpoint=endpoint, api_version=config["version"],
                             api_key=config["key"], max_retries=0, timeout=120)
    conversation = list(messages)
    for _ in range(6):
        kwargs = dict(model=deployment, messages=conversation, stream=True, tools=TOOLS,
                      stream_options={"include_usage": True}, max_completion_tokens=4096)
        if effort != "Model default":
            kwargs["reasoning_effort"] = effort.lower()
        calls = {}
        text = []
        with client.chat.completions.create(**kwargs) as stream:
            for chunk in stream:
                if chunk.usage:
                    usage_callback(chunk.usage.prompt_tokens, chunk.usage.completion_tokens)
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta.content:
                    text.append(delta.content)
                    yield delta.content
                for part in delta.tool_calls or []:
                    call = calls.setdefault(part.index, {"id": "", "type": "function",
                        "function": {"name": "", "arguments": ""}})
                    if part.id:
                        call["id"] += part.id
                    if part.function:
                        call["function"]["name"] += part.function.name or ""
                        call["function"]["arguments"] += part.function.arguments or ""
        if not calls:
            return
        ordered = [calls[i] for i in sorted(calls)]
        conversation.append({"role": "assistant", "content": "".join(text) or None, "tool_calls": ordered})
        for call in ordered:
            try:
                result = execute(call["function"]["name"], call["function"]["arguments"], attachments, generated)
            except Exception as exc:
                result = {"error": str(exc)}
            import json
            conversation.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result, default=str)})
    yield "\nThe workspace tool limit was reached. Please continue in another message."
