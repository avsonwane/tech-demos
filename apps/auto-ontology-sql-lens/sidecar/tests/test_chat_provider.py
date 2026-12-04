"""Chat provider selection. The default stays Anthropic. No network."""

import os

os.environ.setdefault("LENS_FORCE_SAMPLE", "1")
os.environ.pop("ANTHROPIC_API_KEY", None)

from chat_provider import (
    ANTHROPIC_CHAT_URL,
    DEFAULT_GEMINI_CHAT_MODEL,
    GEMINI_CHAT_URL,
    GEMINI_FLASH_CHAT_MODEL,
    chat_provider,
    completion_target,
    gemini_chat_model,
    library_model_name,
    note_usage,
    provider_tokens,
)


def test_the_default_provider_is_anthropic(monkeypatch):
    monkeypatch.delenv("CHAT_PROVIDER", raising=False)
    monkeypatch.delenv("GEMINI_CHAT_MODEL", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    assert chat_provider() == "anthropic"
    assert library_model_name() == "openai/claude-sonnet-4-5"
    assert gemini_chat_model() == DEFAULT_GEMINI_CHAT_MODEL
    assert gemini_chat_model() == "gemini-3.1-pro-preview"
    assert GEMINI_FLASH_CHAT_MODEL == "gemini-3.8-flash"
    assert gemini_chat_model() != GEMINI_FLASH_CHAT_MODEL


def test_gemini_is_selected_only_when_asked(monkeypatch):
    monkeypatch.setenv("CHAT_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_CHAT_MODEL", raising=False)
    assert chat_provider() == "gemini"
    assert library_model_name() == "openai/gemini-3.1-pro-preview"
    monkeypatch.setenv("GEMINI_CHAT_MODEL", "gemini-3.8-flash")
    assert gemini_chat_model() == "gemini-3.8-flash"
    assert library_model_name() == "openai/gemini-3.8-flash"
    monkeypatch.setenv("CHAT_PROVIDER", "nope")
    assert chat_provider() == "anthropic"


def test_gemini_chat_uses_the_openai_compatible_endpoint():
    url, model = completion_target("openai/gemini-3.1-pro-preview")
    assert url == GEMINI_CHAT_URL
    assert model == "gemini-3.1-pro-preview"
    url, model = completion_target("openai/claude-sonnet-4-5")
    assert url == ANTHROPIC_CHAT_URL
    assert model == "claude-sonnet-4-5"


def test_token_counts_stay_on_the_provider_that_returned_them():
    before_gemini = provider_tokens("gemini")
    before_anthropic = provider_tokens("anthropic")
    note_usage("gemini-3.1-pro-preview", {"usage": {"prompt_tokens": 3, "completion_tokens": 4}})
    note_usage("claude-sonnet-4-5", {"usage": {"input_tokens": 1, "output_tokens": 2}})
    assert provider_tokens("gemini")[0] - before_gemini[0] == 3
    assert provider_tokens("gemini")[1] - before_gemini[1] == 4
    assert provider_tokens("anthropic")[0] - before_anthropic[0] == 1
    assert provider_tokens("anthropic")[1] - before_anthropic[1] == 2
