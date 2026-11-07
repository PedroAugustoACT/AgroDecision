"""Leitura dos protocolos sintéticos consultados pelo agente LLM."""

from pathlib import Path

from app.models.llm_agent import ProtocolSet

DEFAULT_PROTOCOLS_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "protocols" / "tomato_protocols.json"
)


def load_protocols(path: Path = DEFAULT_PROTOCOLS_PATH) -> ProtocolSet:
    return ProtocolSet.model_validate_json(path.read_text(encoding="utf-8"))
