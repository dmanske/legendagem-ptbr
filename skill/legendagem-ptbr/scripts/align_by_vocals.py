#!/usr/bin/env python3
"""Encaixa entrada e saída de cada cue de música na voz isolada pelo Demucs.

Em música, a sincronia sai da voz isolada, nunca dos tempos do Whisper ou do
Scribe. Este script recebe um SRT com tempos APROXIMADOS (do ASR, da letra que
aparece na tela ou de marcação à mão) e a faixa `vocals.wav` do Demucs, e:

- acha os trechos em que há voz, a cada 10 ms. Conta como voz o que passa do
  limiar absoluto E não está 12 dB (ou --queda) abaixo do pico do último
  segundo: no canto contínuo o eco do vocal isolado não chega ao silêncio, mas
  a voz cai entre um verso e outro. Pausas menores que 0,15 s não separam
  trechos; estalos menores que 0,08 s são ignorados;
- entrada: o começo de trecho de voz mais próximo do início aproximado, dentro
  da janela (padrão 1,5 s) e depois da entrada do cue anterior;
- saída: o fim de trecho de voz mais próximo do fim aproximado, dentro da
  janela, sem passar da entrada do cue seguinte;
- sem borda na janela (canto contínuo entre duas células), mantém o tempo
  aproximado e marca "SEM BORDA" no log para conferir.

É medição de energia, não escuta: coral, ad-libs ("oh", "yeah") e respiração
forte também têm energia. Revisar o log à mão antes de entregar.

Uso (com o Python do ambiente do Demucs, que tem numpy e soundfile):
  ~/.local/share/legendagem-ptbr/demucs-venv/bin/python align_by_vocals.py \\
      aproximado.srt vocals.wav saida.srt [--janela 1.5] [--limiar -45]
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

PASSO = 0.01  # 10 ms por valor de dB
PAUSA_MIN = 0.15
TRECHO_MIN = 0.08
FOLGA = 0.04  # espaço mínimo entre um cue e o seguinte
DURACAO_MIN = 0.3


def limiar_padrao(db: list[float]) -> float:
    ordenado = sorted(db)
    p95 = ordenado[int(len(ordenado) * 0.95)] if ordenado else -20.0
    return max(p95 - 30.0, -55.0)


def picos_locais(db: list[float], raio: int) -> list[float]:
    """Máximo de db[k-raio : k+raio+1] para cada k, em O(n)."""
    from collections import deque

    n, fila, saida = len(db), deque(), [0.0] * len(db)
    for k in range(n + raio):
        if k < n:
            while fila and db[fila[-1]] <= db[k]:
                fila.pop()
            fila.append(k)
        centro = k - raio
        if centro >= 0:
            while fila[0] < centro - raio:
                fila.popleft()
            saida[centro] = db[fila[0]]
    return saida


def trechos_de_voz(db: list[float], limiar: float, queda: float = 12.0) -> list[tuple[float, float]]:
    picos = picos_locais(db, round(1.0 / PASSO))
    ativos = [v > limiar and v > pico - queda for v, pico in zip(db, picos)]
    trechos: list[list[int]] = []
    k = 0
    while k < len(ativos):
        if ativos[k]:
            ini = k
            while k < len(ativos) and ativos[k]:
                k += 1
            if trechos and ini - trechos[-1][1] < round(PAUSA_MIN / PASSO):
                trechos[-1][1] = k
            else:
                trechos.append([ini, k])
        else:
            k += 1
    return [(a * PASSO, b * PASSO) for a, b in trechos if (b - a) * PASSO >= TRECHO_MIN]


def mais_proximo(alvo: float, opcoes: list[float]) -> float | None:
    return min(opcoes, key=lambda t: abs(t - alvo)) if opcoes else None


def alinhar(db, cues, janela: float = 1.5, limiar: float | None = None, queda: float = 12.0):
    """cues: lista de (inicio, fim, texto) aproximados. Devolve (novos_cues, log)."""
    limiar = limiar_padrao(db) if limiar is None else limiar
    trechos = trechos_de_voz(db, limiar, queda)
    inicios = [a for a, _ in trechos]
    fins = [b for _, b in trechos]
    log: list[str] = []

    entradas: list[float] = []
    sem_entrada: set[int] = set()
    for i, (s0, _, _) in enumerate(cues):
        piso = entradas[-1] + DURACAO_MIN if entradas else 0.0
        t = mais_proximo(s0, [a for a in inicios if abs(a - s0) <= janela and a >= piso])
        if t is None:
            t = max(s0, piso)
            sem_entrada.add(i)
        entradas.append(t)

    saida: list[tuple[float, float, str]] = []
    for i, (s0, e0, txt) in enumerate(cues):
        ini = entradas[i]
        teto = entradas[i + 1] - FOLGA if i + 1 < len(cues) else float("inf")
        t = mais_proximo(e0, [b for b in fins if abs(b - e0) <= janela and ini + DURACAO_MIN <= b <= teto])
        sem_saida = t is None
        if t is None:
            t = min(e0, teto)
        if t <= ini:
            t = min(ini + DURACAO_MIN, teto)
        saida.append((ini, t, txt))

        marcas = []
        if i in sem_entrada:
            marcas.append("SEM BORDA na entrada")
        if sem_saida:
            marcas.append("SEM BORDA na saída")
        if abs(ini - s0) > 0.8 or abs(t - e0) > 0.8:
            marcas.append("CONFERIR: mudou mais de 0,8 s")
        if marcas or abs(ini - s0) > 0.05 or abs(t - e0) > 0.05:
            primeira = txt.splitlines()[0][:40] if txt else ""
            log.append(
                f"{i + 1:4d} {s0:8.2f}->{ini:8.2f} ({ini - s0:+.2f})  "
                f"{e0:8.2f}->{t:8.2f} ({t - e0:+.2f})  {primeira}"
                + (f"  [{'; '.join(marcas)}]" if marcas else "")
            )
    return saida, log


def ler_srt(texto: str):
    cues = []
    for bloco in re.split(r"\n\s*\n", texto.strip()):
        linhas = bloco.strip().splitlines()
        if len(linhas) < 3:
            continue
        m = re.match(r"(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)", linhas[1])
        if not m:
            continue
        g = list(map(int, m.groups()))
        ini = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        fim = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        cues.append((ini, fim, "\n".join(linhas[2:])))
    return cues


def ts(x: float) -> str:
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def db_da_voz(caminho: str) -> list[float]:
    import numpy as np
    import soundfile as sf

    audio, sr = sf.read(caminho)
    if audio.ndim > 1:
        audio = audio.mean(1)
    hop = int(sr * PASSO)
    n = len(audio) // hop
    quadros = audio[: n * hop].reshape(n, hop)
    return (20 * np.log10(np.sqrt((quadros**2).mean(1)) + 1e-9)).tolist()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("srt")
    ap.add_argument("vocals")
    ap.add_argument("saida")
    ap.add_argument("--janela", type=float, default=1.5)
    ap.add_argument("--limiar", type=float, default=None, help="dB; padrão: pico (p95) menos 30 dB")
    ap.add_argument("--queda", type=float, default=12.0, help="dB abaixo do pico do último segundo que contam como pausa")
    ap.add_argument("--trechos", action="store_true", help="lista os trechos de voz achados")
    args = ap.parse_args()

    db = db_da_voz(args.vocals)
    limiar = limiar_padrao(db) if args.limiar is None else args.limiar
    if args.trechos:
        for a, b in trechos_de_voz(db, limiar, args.queda):
            print(f"voz {a:8.2f} - {b:8.2f}")
    cues = ler_srt(Path(args.srt).read_text(encoding="utf-8-sig"))
    novos, log = alinhar(db, cues, args.janela, limiar, args.queda)
    with open(args.saida, "w", encoding="utf-8") as f:
        for i, (a, b, t) in enumerate(novos, 1):
            f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n")
    print(f"limiar {limiar:.1f} dB")
    print("\n".join(log))
    print(f"{len(log)} de {len(novos)} cues mudaram ou têm marca. Revisar o log antes de entregar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
