#!/usr/bin/env python3
"""Verifica requisitos locais sem ler nem revelar credenciais."""

from __future__ import annotations

import argparse
import json
import importlib.util
import os
import platform
import shutil
import sys
from pathlib import Path


def whisper_local_ok() -> bool:
    """Confere de verdade: algum Python candidato importa mlx-whisper ou faster-whisper."""
    spec = importlib.util.spec_from_file_location(
        "transcribe_local_whisper", Path(__file__).with_name("transcribe_local_whisper.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.python_com_motor() is not None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    # Codex e Claude Code instalam a skill em lugares diferentes: vale o primeiro que existir
    candidatos = [codex_home / "skills" / "legendagem-ptbr", Path.home() / ".claude" / "skills" / "legendagem-ptbr"]
    skill_path = next((c for c in candidatos if (c / "SKILL.md").is_file()), candidatos[0])
    version_path = skill_path / "VERSION"
    checks = {
        "system": platform.system(),
        "python": platform.python_version(),
        "python_supported": sys.version_info >= (3, 9),
        "ffmpeg": shutil.which("ffmpeg"),
        "ffprobe": shutil.which("ffprobe"),
        "elevenlabs_key": bool(os.environ.get("ELEVENLABS_API_KEY", "").strip()),
        "demucs": (
            Path(os.environ.get("LEGENDAGEM_HOME", Path.home() / ".local/share/legendagem-ptbr"))
            / "demucs-venv" / "bin" / "python"
        ).is_file(),
        "whisper_local": whisper_local_ok(),
        "skill_installed": (skill_path / "SKILL.md").is_file(),
        "version": version_path.read_text(encoding="utf-8").strip()
        if version_path.is_file()
        else None,
    }
    checks["ready"] = bool(
        checks["python_supported"]
        and checks["ffmpeg"]
        and checks["ffprobe"]
        and (checks["whisper_local"] or checks["elevenlabs_key"])
        and checks["skill_installed"]
    )

    if args.json:
        print(json.dumps(checks, ensure_ascii=False, indent=2))
    else:
        print("Legendagem Profissional PT-BR — diagnóstico")
        print(f"Sistema: {checks['system']} | Python: {checks['python']}")
        print(f"Skill: {'OK' if checks['skill_installed'] else 'AUSENTE'}")
        print(f"Versão: {checks['version'] or 'NÃO IDENTIFICADA'}")
        print(f"FFmpeg: {'OK' if checks['ffmpeg'] else 'AUSENTE'}")
        print(f"FFprobe: {'OK' if checks['ffprobe'] else 'AUSENTE'}")
        print(f"ElevenLabs: {'CONFIGURADA' if checks['elevenlabs_key'] else 'SEM CHAVE'}")
        print(
            "Demucs (obrigatório em música, voz isolada): "
            + ("OK" if checks["demucs"] else "AUSENTE — scripts/separate_vocals.sh --install")
        )
        print(
            "Whisper local (transcrição principal): "
            + ("OK" if checks["whisper_local"] else "AUSENTE — ver docs/INSTALLATION.md")
        )
        result = "pronto para usar" if checks["ready"] else "configuração incompleta"
        print(f"Resultado: {result}.")
    return 0 if checks["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
