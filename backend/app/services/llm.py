"""Provider-agnostic LLM calls (Anthropic or OpenAI).

The model is only ever given text and asked for text back. It has no tools and
cannot send email, so a malicious email can't make it take actions.
"""

from app.config import get_settings


class LLMError(RuntimeError):
    """Raised when the LLM provider can't be reached or rejects the request
    (missing key, no credits, bad model name, rate limit...)."""


def complete(
    system: str, user: str, *, max_tokens: int = 800, json_mode: bool = False, purpose: str = "other"
) -> str:
    settings = get_settings()
    provider = settings.llm_provider.lower()
    from app.services import usage as usage_log

    usage_log.check_daily_limit()

    if provider == "anthropic":
        if not settings.anthropic_api_key:
            raise LLMError("ANTHROPIC_API_KEY is not set")
        import anthropic

        try:
            client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
            resp = client.messages.create(
                model=settings.anthropic_model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except anthropic.APIError as exc:
            raise LLMError(f"Anthropic API error: {_message(exc)}") from exc
        _track(purpose, settings.anthropic_model, getattr(resp, "usage", None), "input_tokens", "output_tokens")
        return "".join(block.text for block in resp.content if getattr(block, "type", "") == "text")

    if provider == "openai":
        if not settings.openai_api_key:
            raise LLMError("OPENAI_API_KEY is not set")
        import openai

        kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
        try:
            client = openai.OpenAI(api_key=settings.openai_api_key)
            resp = client.chat.completions.create(
                model=settings.openai_model,
                # Newer OpenAI models only accept max_completion_tokens.
                max_completion_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                **kwargs,
            )
        except openai.APIError as exc:
            raise LLMError(f"OpenAI API error: {_message(exc)}") from exc
        _track(purpose, settings.openai_model, getattr(resp, "usage", None), "prompt_tokens", "completion_tokens")
        return resp.choices[0].message.content or ""

    raise LLMError(f"Unknown LLM_PROVIDER: {settings.llm_provider}")


def _track(purpose: str, model: str, usage, in_field: str, out_field: str) -> None:
    if usage is None:
        return
    from app.services import usage as usage_log  # imported lazily: models import config

    usage_log.record(
        purpose=purpose, model=model,
        input_tokens=getattr(usage, in_field, 0) or 0, output_tokens=getattr(usage, out_field, 0) or 0,
    )


def _message(exc: Exception) -> str:
    status = getattr(exc, "status_code", None)
    text = getattr(exc, "message", None) or str(exc)
    return f"{status} - {text}" if status else text
