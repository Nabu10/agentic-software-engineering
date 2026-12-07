"""Optional LLM layer. Returns None when no provider/key is configured, so the
deterministic agents always work. Never requires a key to run the demo."""
import os

def available_provider():
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    return None

def generate(prompt: str, system: str = "You are a senior software engineering agent.") -> str | None:
    """Best-effort LLM call. Returns None on any failure / when unconfigured."""
    provider = available_provider()
    if provider is None:
        return None
    try:
        if provider == "openai":
            from openai import OpenAI
            client = OpenAI()
            resp = client.chat.completions.create(
                model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                max_tokens=800, temperature=0.2)
            return resp.choices[0].message.content
        else:
            import anthropic
            client = anthropic.Anthropic()
            resp = client.messages.create(
                model=os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
                max_tokens=800, system=system,
                messages=[{"role": "user", "content": prompt}])
            return resp.content[0].text
    except Exception:
        return None
