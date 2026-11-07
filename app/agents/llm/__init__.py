"""Agente LLM da AgroDecision: avalia casos com base em protocolos sintéticos."""

from app.agents.llm.agent import LLMAgent
from app.agents.llm.protocols import load_protocols

__all__ = ["LLMAgent", "load_protocols"]
