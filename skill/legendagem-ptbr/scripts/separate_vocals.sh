#!/usr/bin/env bash
# Separa a voz de um áudio ou vídeo com o Demucs (htdemucs, duas faixas).
# Na primeira vez, instala o Demucs num ambiente Python próprio, fora do
# Python do sistema. O PyTorch ocupa cerca de 1 GB. Em música o Demucs é
# obrigatório: o pedido para legendar uma música já vale como autorização.
#
# Uso:
#   separate_vocals.sh --check              # só diz se o Demucs já está instalado
#   separate_vocals.sh --install            # só instala
#   separate_vocals.sh <midia> <pasta-saida>
# Saída: <pasta-saida>/vocals.wav e <pasta-saida>/no_vocals.wav
set -eu

BASE="${LEGENDAGEM_HOME:-$HOME/.local/share/legendagem-ptbr}"
VENV="$BASE/demucs-venv"
PY="$VENV/bin/python"

installed() {
  # torch.from_numpy pega o caso do Mac Intel: o PyTorch 2.2 (último para Intel)
  # não funciona com numpy 2 ("Numpy is not available").
  [ -x "$PY" ] && "$PY" -c "import demucs, soundfile, numpy, torch; torch.from_numpy(numpy.zeros(1))" >/dev/null 2>&1
}

install() {
  if installed; then
    echo "Demucs já instalado em $VENV"
    return 0
  fi
  echo "Instalando Demucs em $VENV (PyTorch, cerca de 1 GB)..."
  mkdir -p "$BASE"
  python3 -m venv "$VENV"
  "$PY" -m pip install -q --upgrade pip
  "$PY" -m pip install -q demucs soundfile numpy
  if ! installed; then
    "$PY" -m pip install -q "numpy<2"
  fi
  if installed; then echo "Demucs instalado."; else echo "ERRO: Demucs não funciona em $VENV" >&2; exit 1; fi
}

case "${1:-}" in
  --check)
    if installed; then echo "DEMUCS: OK ($VENV)"; exit 0; else echo "DEMUCS: AUSENTE"; exit 1; fi
    ;;
  --install)
    install
    exit 0
    ;;
  ""|-h|--help)
    sed -n 2,12p "$0"
    exit 0
    ;;
esac

SRC="$1"
OUT="${2:?informe a pasta de saída}"
install
mkdir -p "$OUT"
TMP="$OUT/_stereo.wav"
ffmpeg -v error -y -i "$SRC" -vn -ac 2 -ar 44100 "$TMP"
if ! "$PY" -m demucs --two-stems=vocals -n htdemucs -o "$OUT/_demucs" "$TMP" >"$OUT/_demucs.log" 2>&1; then
  tail -5 "$OUT/_demucs.log" >&2
  echo "ERRO: o Demucs falhou (log em $OUT/_demucs.log)" >&2
  exit 1
fi
rm -f "$OUT/_demucs.log"
mv "$OUT/_demucs/htdemucs/_stereo/vocals.wav" "$OUT/vocals.wav"
mv "$OUT/_demucs/htdemucs/_stereo/no_vocals.wav" "$OUT/no_vocals.wav"
rm -rf "$OUT/_demucs" "$TMP"
echo "OK: $OUT/vocals.wav"
