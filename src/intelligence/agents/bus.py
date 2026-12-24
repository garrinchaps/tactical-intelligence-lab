"""Quadro de mensagens entre agentes: quem disse o quê, com qual evidência e confiança — e o registro em disco."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

KINDS = {"tarefa": "📨", "resultado": "📊", "alerta": "⚠️", "veto": "⛔", "divergencia": "⚖️", "ok": "✅",
         "conclusao": "🏁"}


@dataclass
class Message:
    de: str
    para: str
    tipo: str                        # tarefa | resultado | alerta | veto | divergencia | ok | conclusao
    texto: str
    dados: Dict[str, Any] = field(default_factory=dict)
    evidencia: str = ""
    confianca: Optional[float] = None
    t: str = field(default_factory=lambda: _dt.datetime.now().isoformat(timespec="seconds"))

    def line(self) -> str:
        conf = "" if self.confianca is None else f" · confiança {100 * self.confianca:.0f}%"
        ev = f" — _{self.evidencia}_" if self.evidencia else ""
        return f"{KINDS.get(self.tipo, '•')} **{self.de} → {self.para}:** {self.texto}{ev}{conf}"


class Board:
    """Quadro comum. `facts` guarda os resultados que os outros agentes leem (nunca texto solto)."""

    def __init__(self, pedido: Dict[str, Any]):
        self.pedido = pedido
        self.messages: List[Message] = []
        self.facts: Dict[str, Any] = {}
        self.vetos: Dict[str, List[str]] = {}       # pessoa → motivos (Fiscalizador/Auditor)
        self.alertas: List[str] = []

    def post(self, de: str, para: str, tipo: str, texto: str, **kw) -> Message:
        m = Message(de, para, tipo, texto, **kw)
        self.messages.append(m)
        return m

    def veto(self, de: str, who: str, why: str) -> None:
        self.vetos.setdefault(str(who), []).append(f"{de}: {why}")
        self.post(de, "Coordenador", "veto", f"{who} barrado — {why}")

    def fingerprint(self) -> str:
        raw = json.dumps(self.pedido, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()[:12]

    def trace(self) -> Dict[str, Any]:
        return {"pedido": self.pedido, "impressao": self.fingerprint(),
                "mensagens": [asdict(m) for m in self.messages], "vetos": self.vetos, "alertas": self.alertas}


def log_dir() -> Path:
    return Path(os.environ.get("TIL_AGENTS_DIR") or "data/learning")


def save_trace(board: Board) -> Optional[str]:
    """Histórico de decisões (data/learning/agent_traces.jsonl). Falha de disco não derruba a resposta."""
    try:
        d = log_dir()
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "agent_traces.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"quando": _dt.datetime.now().isoformat(timespec="seconds"), **board.trace()},
                               ensure_ascii=False, default=str) + "\n")
        return board.fingerprint()
    except Exception:
        return None
