"""Owner: A. One tiny LLM wrapper, provider chosen in .env (LLM_PROVIDER=openai|anthropic, MODEL_NAME=...).
Returns None from get_llm() when no key is set, so the whole agent still runs offline (deterministic mode)."""
import os


class LLM:
    def __init__(self, provider: str, model: str):
        self.provider, self.model = provider, model
        if provider == "local":
            from openai import OpenAI
            self.client = OpenAI(base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434/v1"), api_key="local", timeout=120)
        elif provider == "openai":
            from openai import OpenAI
            self.client = OpenAI(timeout=30)
        elif provider == "anthropic":
            import anthropic
            self.client = anthropic.Anthropic(timeout=30)
        else:
            raise ValueError("LLM_PROVIDER must be 'local', 'openai' or 'anthropic'")
        self.calls = 0

    def complete(self, system: str, user: str, max_tokens: int = 400) -> str:
        self.calls += 1
        if self.provider in ("openai", "local"):
            kw = {"max_tokens": max_tokens} if self.provider == "local" else {"max_completion_tokens": max_tokens}
            r = self.client.chat.completions.create(
                model=self.model, **kw,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
            return (r.choices[0].message.content or "").strip()
        r = self.client.messages.create(model=self.model, max_tokens=max_tokens, system=system,
                                        messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in r.content if b.type == "text").strip()


def get_llm():
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    provider, model = os.getenv("LLM_PROVIDER", "").lower(), os.getenv("MODEL_NAME", "")
    key = "local" if provider == "local" else os.getenv("OPENAI_API_KEY" if provider == "openai" else "ANTHROPIC_API_KEY")
    if not (provider and model and key):
        return None
    try:
        return LLM(provider, model)
    except Exception:
        return None
