"""Specialised agents for the Agentic Software Engineering Platform.

Each agent is a plain module with a ``run(ctx)`` function. Agents work in two
modes: deterministic (template + real code edits + real test runs, no API key
needed) and LLM-assisted (OpenAI/Anthropic via env vars, when available).
"""
