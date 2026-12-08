#!/usr/bin/env python3
"""Transcreve áudio com Whisper large-v3 local (sem internet, sem custo).

Motores, nesta ordem: mlx-whisper (Mac com chip Apple) e faster-whisper (Intel,
Linux, Windows). Grava o JSON no mesmo formato do Scribe v2 (lista "words" com
"text", "start", "end" e "type"), para os demais scripts da skill funcionarem
igual, e acrescenta "auditoria":

- repetição: a mesma palavra ou frase curta repetida muitas vezes seguidas
  (o Whisper "alucina" assim sobre vocalização, música ou silêncio e engole os
  versos reais). Cada janela repetida é transcrita de novo com o modelo
  alternativo (turbo <-> large) e trocada quando melhora;
- buracos: intervalos longos sem palavra, para conferir;
- tempos inválidos: palavra com fim antes do início.

O Whisper não separa falantes. Quando a diarização for necessária, usar o
Scribe v2 (transcribe_scribe_v2.py).

Python com o motor instalado: se o Python atual não tiver mlx-whisper nem
faster-whisper, o script tenta, nesta ordem, LEGENDAGEM_WHISPER_PYTHON, a linha
LEGENDAGEM_WHISPER_PYTHON=... de ~/.config/legendagem-ptbr/whisper.env e
~/.local/share/legendagem-ptbr/whisper-venv/bin/python.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

MODELOS = {
    "mlx": {"large": "mlx-community/whisper-large-v3-mlx", "turbo": "mlx-community/whisper-large-v3-turbo"},
    "faster": {"large": "large-v3", "turbo": "large-v3-turbo"},
}
REPETICAO_PALAVRA = 6      # a mesma palavra 6 vezes seguidas
REPETICAO_FRASE = 4        # a mesma frase de 2 a 4 palavras 4 vezes seguidas
BURACO_SEGUNDOS = 8.0


# ---------------------------------------------------------------- conferência

def normalizar(texto: str) -> str:
    return re.sub(r"[^\w']+", "", texto.lower())


def achar_repeticoes(words: list[dict], minimo_palavra: int = REPETICAO_PALAVRA,
                     minimo_frase: int = REPETICAO_FRASE) -> list[dict]:
    """Janelas em que uma palavra ou frase curta se repete seguidamente."""
    tokens = [normalizar(w["text"]) for w in words]
    janelas = []
    i = 0
    while i < len(tokens):
        achou = None
        for n in (1, 2, 3, 4):
            if i + n > len(tokens) or not all(tokens[i:i + n]):
                continue
            bloco = tokens[i:i + n]
            vezes = 1
            while tokens[i + vezes * n:i + (vezes + 1) * n] == bloco:
                vezes += 1
            minimo = minimo_palavra if n == 1 else minimo_frase
            if vezes >= minimo and (achou is None or vezes * n > achou[1] * achou[0]):
                achou = (n, vezes)
        if achou:
            n, vezes = achou
            fim = i + n * vezes - 1
            janelas.append({
                "inicio": words[i]["start"], "fim": words[fim]["end"],
                "texto": " ".join(tokens[i:i + n]), "vezes": vezes,
                "indice_inicial": i, "indice_final": fim,
            })
            i = fim + 1
        else:
            i += 1
    return janelas


def achar_buracos(words: list[dict], limite: float = BURACO_SEGUNDOS) -> list[dict]:
    return [
        {"inicio": a["end"], "fim": b["start"], "segundos": round(b["start"] - a["end"], 2)}
        for a, b in zip(words, words[1:]) if b["start"] - a["end"] > limite
    ]


def achar_tempos_invalidos(words: list[dict]) -> list[dict]:
    return [{"indice": k, "texto": w["text"], "inicio": w["start"], "fim": w["end"]}
            for k, w in enumerate(words) if w["end"] < w["start"]]


def auditar(words: list[dict]) -> dict:
    return {
        "repeticoes": achar_repeticoes(words),
        "buracos": achar_buracos(words),
        "tempos_invalidos": achar_tempos_invalidos(words),
    }


def maior_repeticao(words: list[dict]) -> int:
    return max((j["vezes"] for j in achar_repeticoes(words, 2, 2)), default=0)


def pontuacao(words: list[dict]) -> float:
    """Palavras diferentes ponderadas pela confiança média do próprio Whisper."""
    if not words:
        return 0.0
    distintas = len({normalizar(w["text"]) for w in words} - {""})
    confianca = sum(float(w.get("probability", 0.5)) for w in words) / len(words)
    return distintas * confianca


def melhor_tentativa(antes: list[dict], tentativas: list[list[dict]]) -> list[dict] | None:
    """A tentativa que tira a repetição e tem a maior pontuação; None se nenhuma melhora."""
    validas = [n for n in tentativas if n and maior_repeticao(n) < maior_repeticao(antes)
               and pontuacao(n) > pontuacao(antes)]
    return max(validas, key=pontuacao) if validas else None


def trocar_janela(words: list[dict], inicio: float, fim: float, novas: list[dict]) -> list[dict]:
    """Troca as palavras inteiras dentro de [inicio, fim] pelas novas, mantendo a ordem.

    Palavra que cruza a borda fica (o recorte não a tem inteira) e nenhuma palavra
    nova pode se sobrepor a ela.
    """
    def dentro(w):
        return w["start"] >= inicio and w["end"] <= fim
    fica = [w for w in words if not dentro(w)]
    bordas = [w for w in fica if w["end"] > inicio and w["start"] < fim]
    novas = [w for w in novas if dentro(w)
             and not any(n["start"] < b["end"] and n["end"] > b["start"] for b in bordas for n in (w,))]
    return sorted(fica + novas, key=lambda w: (w["start"], w["end"]))


# ---------------------------------------------------------------- motores

def motor_disponivel() -> str | None:
    if importlib.util.find_spec("mlx_whisper"):
        return "mlx"
    if importlib.util.find_spec("faster_whisper"):
        return "faster"
    return None


def base_da_skill() -> Path:
    return Path(os.environ.get("LEGENDAGEM_HOME", Path.home() / ".local/share/legendagem-ptbr"))


def candidatos_de_python() -> list[str]:
    lista = []
    if os.environ.get("LEGENDAGEM_WHISPER_PYTHON"):
        lista.append(os.environ["LEGENDAGEM_WHISPER_PYTHON"])
    config = Path.home() / ".config" / "legendagem-ptbr" / "whisper.env"
    if config.is_file():
        for linha in config.read_text(encoding="utf-8").splitlines():
            if linha.strip().startswith("LEGENDAGEM_WHISPER_PYTHON="):
                lista.append(linha.split("=", 1)[1].strip().strip('"').strip("'"))
    venv = base_da_skill() / "whisper-venv"
    lista.append(str(venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")))
    return [os.path.expanduser(p) for p in lista]


def python_com_motor() -> str | None:
    """'' se o Python atual já tem o motor; senão o primeiro candidato que importa um motor."""
    if motor_disponivel():
        return ""
    teste = "import importlib.util as u, sys; sys.exit(0 if (u.find_spec('mlx_whisper') or u.find_spec('faster_whisper')) else 1)"
    for py in candidatos_de_python():
        if not Path(py).is_file() or os.path.abspath(py) == os.path.abspath(sys.executable):
            continue
        try:
            if subprocess.run([py, "-c", teste], capture_output=True, timeout=60).returncode == 0:
                return py
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def transcrever(audio: Path, motor: str, modelo: str, idioma: str | None, offset: float = 0.0,
                reforco: bool = False) -> list[dict]:
    """reforco=True: limites mais rígidos contra alucinação e temperatura 0 (resultado sempre igual)."""
    extra = {"temperature": 0.0, "compression_ratio_threshold": 1.8, "no_speech_threshold": 0.3} if reforco else {}
    words = []
    if motor == "mlx":
        import mlx_whisper
        r = mlx_whisper.transcribe(str(audio), path_or_hf_repo=MODELOS["mlx"][modelo], language=idioma,
                                   word_timestamps=True, condition_on_previous_text=False, **extra)
        for s in r.get("segments", []):
            for w in s.get("words", []):
                words.append({"text": w["word"].strip(), "start": round(w["start"] + offset, 3),
                              "end": round(w["end"] + offset, 3), "type": "word",
                              "probability": round(float(w.get("probability", 0)), 3)})
        return words
    from faster_whisper import WhisperModel
    m = WhisperModel(MODELOS["faster"][modelo], compute_type="int8")
    segmentos, _ = m.transcribe(str(audio), language=idioma, word_timestamps=True,
                                condition_on_previous_text=False, **extra)
    for s in segmentos:
        for w in s.words or []:
            words.append({"text": w.word.strip(), "start": round(w.start + offset, 3),
                          "end": round(w.end + offset, 3), "type": "word",
                          "probability": round(float(w.probability), 3)})
    return words


def recortar(audio: Path, inicio: float, fim: float, destino: Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{inicio:.3f}", "-to", f"{fim:.3f}",
                    "-i", str(audio), "-ac", "1", "-ar", "16000", str(destino)], check=True)


def refazer_repeticoes(audio: Path, words: list[dict], motor: str, modelo: str,
                       idioma: str | None) -> tuple[list[dict], list[dict]]:
    alternativo = "turbo" if modelo == "large" else "large"
    registro = []
    for janela in achar_repeticoes(words):
        ini, fim = max(0.0, janela["inicio"] - 1.0), janela["fim"] + 1.0
        tentativas = []
        with tempfile.TemporaryDirectory() as pasta:
            trecho = Path(pasta) / "trecho.wav"
            recortar(audio, ini, fim, trecho)
            for m in (alternativo, modelo):
                tentativas.append((m, transcrever(trecho, motor, m, idioma, offset=ini, reforco=True)))
        antes = [w for w in words if ini <= w["start"] < fim]
        escolhida = melhor_tentativa(antes, [n for _, n in tentativas])
        if escolhida is not None:
            words = trocar_janela(words, ini, fim, escolhida)
        usado = next((m for m, n in tentativas if n is escolhida), None)
        registro.append({"inicio": round(ini, 2), "fim": round(fim, 2), "repetia": janela["texto"],
                         "vezes": janela["vezes"], "modelos_tentados": [m for m, _ in tentativas],
                         "modelo_usado": usado, "trocado": escolhida is not None,
                         "texto_novo": " ".join(w["text"] for w in (escolhida or []))})
    return words, registro


# ---------------------------------------------------------------- linha de comando

def main() -> int:
    p = argparse.ArgumentParser(description="Transcreve com Whisper large-v3 local, no formato do Scribe v2.")
    p.add_argument("source", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--language", default="auto", help="Código ISO do áudio, ou 'auto' (padrão).")
    p.add_argument("--model", choices=["large", "turbo"], default="large")
    p.add_argument("--no-retry", action="store_true", help="Não refaz as janelas com repetição.")
    args = p.parse_args()
    if not args.source.is_file():
        p.error(f"Arquivo não encontrado: {args.source}")

    motor = motor_disponivel()
    if motor is None:
        # roda de novo com o Python que tem o motor; a guarda impede laço entre candidatos
        py = None if os.environ.get("LEGENDAGEM_WHISPER_REEXEC") else python_com_motor()
        if py:
            ambiente = dict(os.environ, LEGENDAGEM_WHISPER_REEXEC="1")
            return subprocess.run([py, os.path.abspath(__file__), *sys.argv[1:]], env=ambiente).returncode
        print("Whisper local ausente: instale mlx-whisper (chip Apple) ou faster-whisper (Intel) "
              "num ambiente próprio e aponte LEGENDAGEM_WHISPER_PYTHON. Ver docs/CONFIGURATION.md.",
              file=sys.stderr)
        return 2

    idioma = None if args.language == "auto" else args.language
    words = transcrever(args.source, motor, args.model, idioma)
    refeitas = [] if args.no_retry else None
    if not args.no_retry:
        words, refeitas = refazer_repeticoes(args.source, words, motor, args.model, idioma)
    auditoria = auditar(words)
    auditoria["janelas_refeitas"] = refeitas or []
    payload = {
        "provider": "whisper-local", "engine": motor, "model": MODELOS[motor][args.model],
        "language_code": idioma or "auto", "text": " ".join(w["text"] for w in words),
        "words": words, "auditoria": auditoria,
    }
    args.destination.parent.mkdir(parents=True, exist_ok=True)
    args.destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    nao_trocadas = sum(1 for j in auditoria["janelas_refeitas"] if not j["trocado"])
    pend = len(auditoria["repeticoes"]) + len(auditoria["tempos_invalidos"]) + nao_trocadas
    print(f"OK: Whisper local ({motor}, {args.model}) salvou {len(words)} palavras em {args.destination}")
    print(f"Janelas refeitas: {len(auditoria['janelas_refeitas'])} | repetições restantes: "
          f"{len(auditoria['repeticoes'])} | buracos > {BURACO_SEGUNDOS:.0f} s: {len(auditoria['buracos'])} | "
          f"tempos inválidos: {len(auditoria['tempos_invalidos'])}")
    if pend:
        print("CONFERIR: ainda há trechos suspeitos; ver 'auditoria' no JSON. Se não resolver, usar o Scribe v2.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
