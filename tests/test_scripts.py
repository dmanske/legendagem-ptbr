from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill" / "legendagem-ptbr"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class PublicPackageTests(unittest.TestCase):
    def test_package_contains_current_complete_skill(self):
        self.assertEqual(
            (SKILL / "VERSION").read_text(encoding="utf-8").strip(),
            "2026.12.12.1",
        )
        required = [
            "approved-dialogue-review-rules.md",
            "audiovisual-dialogue-rules.md",
            "contextual-translation-workflow.md",
            "dialogue-selective-rules.md",
            "editorial-rules.md",
            "existing-srt-rules.md",
            "resync-rules.md",
            "music-clean-rules.md",
            "source-verification-rules.md",
        ]
        for filename in required:
            self.assertTrue((SKILL / "references" / filename).is_file(), filename)
        self.assertFalse((SKILL / "scripts" / "transcribe_clip.py").exists())

    def test_skill_contains_entry_and_exit_rules(self):
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        metadata = (SKILL / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn("name: legendagem-ptbr", skill)
        self.assertIn("$legendagem-ptbr", metadata)
        self.assertIn("cue.start = primeira_silaba_audivel", skill)
        self.assertIn("correção exclusiva de saída", skill)
        self.assertIn("piano, reverb ou acompanhamento", readme)
        self.assertIn("meta de 15 CPS", skill)
        self.assertNotIn("alternativa local com Faster-Whisper", skill)
        # clipe: uma linha por legenda (Daniel, 12/12/2026: duas linhas "parece filme")
        musica = (SKILL / "references" / "music-clean-rules.md").read_text(encoding="utf-8")
        self.assertIn("uma linha por legenda", musica)
        self.assertIn("--max-lines 1", skill)
        self.assertNotIn("permitir duas linhas quando uma divisão semântica limpa", musica)

    def test_dialogue_review(self):
        m = load_module("dialogue_review", SKILL / "scripts" / "dialogue_review.py")
        base = [
            (0.0, 1.0, ["Eu queria muito falar com você"]),
            (1.001, 4.0, ["Sobre a festa."]),
        ]
        cues, feitas = m.juntar(base)
        self.assertEqual(len(cues), 1)
        self.assertEqual(len(feitas), 1)
        self.assertEqual(" ".join(cues[0][2]), "Eu queria muito falar com você sobre a festa.")
        self.assertEqual((cues[0][0], cues[0][1]), (0.0, 4.0))
        # Frase encerrada, pausa, diálogo duplo e fala lenta não se juntam.
        for caso in (
            [(0.0, 1.0, ["Eu queria muito falar com você."]), base[1]],
            [base[0], (1.5, 4.0, ["Sobre a festa."])],
            [(0.0, 1.0, ["- Eu queria falar com você", "- Comigo"]), base[1]],
            [(0.0, 1.0, ["Eu queria"]), base[1]],
        ):
            self.assertEqual(m.juntar(caso), (caso, []))
        nome = m.juntar([base[0], (1.001, 4.0, ["Ana, sobre a festa."])], {"Ana"})[0]
        self.assertIn("Ana,", " ".join(nome[0][2]))
        linhas = m.quebrar("Toda aquela água do rio nos pulmões que o matou de uma vez por todas.")
        self.assertTrue(all(len(x) <= 42 for x in linhas))
        self.assertNotIn(linhas[0].split()[-1], m.FRACAS)
        self.assertIsNone(m.quebrar("palavra " * 20))
        self.assertTrue(m.GENERO.search("Se eu for convidada."))
        self.assertFalse(m.GENERO.search("Bom dia."))

    def test_scribe_request_fields(self):
        module = load_module(
            "transcribe_scribe_v2",
            SKILL / "scripts" / "transcribe_scribe_v2.py",
        )
        fields = module.request_fields("en", False, None)
        self.assertEqual(fields["model_id"], "scribe_v2")
        self.assertEqual(fields["timestamps_granularity"], "word")
        self.assertEqual(fields["language_code"], "en")
        self.assertEqual(fields["diarize"], "false")

    def test_validator_accepts_valid_fixture(self):
        completed = subprocess.run(
            [
                sys.executable,
                str(SKILL / "scripts" / "validate_srt.py"),
                str(ROOT / "tests" / "fixtures" / "valid.srt"),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("sem violações", completed.stdout)


if __name__ == "__main__":
    unittest.main()


class ResyncTests(unittest.TestCase):
    def test_uses_reference_times_and_keeps_text(self):
        import tempfile
        ref = ("1\n00:00:10,000 --> 00:00:12,000\nHello there.\n\n"
               "2\n00:00:12,500 --> 00:00:13,000\n(SIGHS)\n\n"
               "3\n00:00:20,000 --> 00:00:21,000\nCome back.\n\n"
               "4\n00:00:21,100 --> 00:00:22,500\nPlease.\n")
        pt = ("1\n00:00:09,200 --> 00:00:11,100\nOlá, você aí.\n\n"
              "2\n00:00:19,200 --> 00:00:21,600\nVolte, por favor.\n")
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "ref.srt").write_text(ref, encoding="utf-8")
            (d / "pt.srt").write_bytes(pt.encode("cp1252"))
            subprocess.run([sys.executable, str(SKILL / "scripts" / "resync_by_reference.py"),
                            str(d / "ref.srt"), str(d / "pt.srt"), str(d / "out.srt")],
                           check=True, capture_output=True)
            out = (d / "out.srt").read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertIn("00:00:10,000 --> 00:00:12,000\nOlá, você aí.", out)
        self.assertIn("00:00:20,000 --> 00:00:22,500\nVolte, por favor.", out)

    def test_traducao_atrasada_em_relacao_a_referencia(self):
        # The Little Things (2021): o PT do Blu-ray vinha ~1,1 s ATRASADO em relação ao
        # inglês do WEB. O script supunha 0,83 s adiantado (caso do The Odyssey), não
        # achava os pares e deixava as falas no tempo errado.
        import json
        import tempfile

        def t(ms):
            return f"00:{ms // 60000:02}:{ms // 1000 % 60:02},{ms % 1000:03}"

        inicios = [10000 + k * 4000 for k in range(10)]
        ref = "".join(f"{k + 1}\n{t(s)} --> {t(s + 1500)}\nLine {k}.\n\n" for k, s in enumerate(inicios))
        pt = "".join(f"{k + 1}\n{t(s + 1100)} --> {t(s + 2600)}\nFala {k}.\n\n" for k, s in enumerate(inicios))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "ref.srt").write_text(ref, encoding="utf-8")
            (d / "pt.srt").write_text(pt, encoding="utf-8")
            subprocess.run([sys.executable, str(SKILL / "scripts" / "resync_by_reference.py"),
                            str(d / "ref.srt"), str(d / "pt.srt"), str(d / "out.srt"),
                            "--relatorio", str(d / "rel.json")],
                           check=True, capture_output=True)
            out = (d / "out.srt").read_text(encoding="utf-8").replace("\r\n", "\n")
            rel = json.loads((d / "rel.json").read_text(encoding="utf-8"))
        for k, s in enumerate(inicios):
            self.assertIn(f"{t(s)} --> {t(s + 1500)}\nFala {k}.", out)
        self.assertEqual(rel["sem_par"], [])


class LocalWhisperAuditTests(unittest.TestCase):
    """Conferência do Whisper local (funções puras; não precisa do Whisper instalado)."""

    def setUp(self):
        self.m = load_module("transcribe_local_whisper", SKILL / "scripts" / "transcribe_local_whisper.py")

    @staticmethod
    def palavras(texto, inicio=0.0, passo=0.5):
        return [{"text": t, "start": inicio + k * passo, "end": inicio + k * passo + 0.4, "type": "word"}
                for k, t in enumerate(texto.split())]

    def test_acha_alucinacao_de_vocalizacao(self):
        # caso real (08/12/2026): "oh, oh, oh…" mais de cem vezes engolindo os versos da canção
        w = self.palavras("Can you hear it " + "oh, " * 40 + "Tell me when the lights go out")
        janelas = self.m.achar_repeticoes(w)
        self.assertEqual(len(janelas), 1)
        self.assertEqual(janelas[0]["texto"], "oh")
        self.assertEqual(janelas[0]["vezes"], 40)

    def test_acha_frase_curta_repetida(self):
        w = self.palavras("thank you " * 5 + "and goodbye")
        janelas = self.m.achar_repeticoes(w)
        self.assertEqual(janelas[0]["texto"], "thank you")
        self.assertEqual(janelas[0]["vezes"], 5)

    def test_refrao_repetido_duas_vezes_nao_e_alucinacao(self):
        w = self.palavras("Overcoming standing for truth Overcoming standing for truth "
                          "the holy wind's coming it's about to blow through")
        self.assertEqual(self.m.achar_repeticoes(w), [])

    def test_troca_so_a_janela(self):
        antes = self.palavras("a b " + "oh " * 8 + "c", passo=1.0)
        novas = [{"text": "Holy", "start": 3.0, "end": 3.5, "type": "word"},
                 {"text": "Spirit", "start": 3.6, "end": 4.0, "type": "word"}]
        janela = self.m.achar_repeticoes(antes)[0]
        depois = self.m.trocar_janela(antes, janela["inicio"], janela["fim"], novas)
        self.assertEqual([w["text"] for w in depois], ["a", "b", "Holy", "Spirit", "c"])

    def test_buracos_e_tempos_invalidos(self):
        w = self.palavras("um dois") + self.palavras("tres", inicio=20.0)
        w.append({"text": "x", "start": 21.0, "end": 20.9, "type": "word"})
        a = self.m.auditar(w)
        self.assertEqual(len(a["buracos"]), 1)
        self.assertEqual(len(a["tempos_invalidos"]), 1)

    def test_troca_nao_perde_palavra_que_cruza_a_borda(self):
        # achado da revisão: palavra de 2,5 a 3,5 s numa janela que começa em 3,0 s sumia
        antes = [{"text": "a", "start": 0.0, "end": 0.4, "type": "word"},
                 {"text": "borda", "start": 2.5, "end": 3.5, "type": "word"},
                 {"text": "oh", "start": 4.0, "end": 4.4, "type": "word"},
                 {"text": "fim", "start": 7.6, "end": 8.6, "type": "word"},
                 {"text": "z", "start": 9.0, "end": 9.4, "type": "word"}]
        novas = [{"text": "Holy", "start": 4.0, "end": 4.5, "type": "word"}]
        depois = self.m.trocar_janela(antes, 3.0, 8.0, novas)
        self.assertEqual([w["text"] for w in depois], ["a", "borda", "Holy", "fim", "z"])

    def test_escolhe_a_tentativa_com_versos_e_nao_o_lixo(self):
        # caso real: uma segunda passada devolveu "arl EUROPA Even if my voice…" com confiança baixa
        lixo = [{"text": t, "start": k, "end": k + 0.4, "type": "word", "probability": 0.05}
                for k, t in enumerate("arl EUROPA even if".split())]
        versos = [{"text": t, "start": k, "end": k + 0.4, "type": "word", "probability": 0.8}
                  for k, t in enumerate("won't be silent nothing's gonna stop me".split())]
        antes = [{"text": "oh", "start": k, "end": k + 0.4, "type": "word", "probability": 0.5} for k in range(20)]
        self.assertIs(self.m.melhor_tentativa(antes, [lixo, versos]), versos)
        self.assertIsNone(self.m.melhor_tentativa(antes, [[]]))


class AlignByVocalsTests(unittest.TestCase):
    """Encaixe de entrada e saída pela voz isolada (Demucs), sem confiar no ASR."""

    def setUp(self):
        self.m = load_module("align_by_vocals", SKILL / "scripts" / "align_by_vocals.py")

    @staticmethod
    def voz(trechos, total=8.0):
        # 1 valor de dB a cada 10 ms: -80 no silêncio, -20 onde há voz
        n = int(total * 100)
        db = [-80.0] * n
        for a, b in trechos:
            for k in range(round(a * 100), round(b * 100)):
                db[k] = -20.0
        return db

    def test_puxa_entrada_e_saida_para_a_voz_real(self):
        # caso real (SOS, 12/12/2026): o ASR adiantava a entrada e cortava a saída
        db = self.voz([(1.0, 2.0), (3.0, 4.5)])
        cues = [(0.4, 1.6, "a"), (2.3, 4.0, "b")]
        out, log = self.m.alinhar(db, cues)
        self.assertEqual([(round(a, 2), round(b, 2)) for a, b, _ in out], [(1.0, 2.0), (3.0, 4.5)])
        self.assertTrue(log)

    def test_canto_continuo_divide_no_ponto_aproximado_sem_sobrepor(self):
        # duas células sem silêncio entre elas: não há borda, a divisão fica no aproximado
        db = self.voz([(1.0, 5.0)])
        out, log = self.m.alinhar(db, [(1.0, 3.0, "a"), (3.0, 5.0, "b")])
        self.assertEqual(round(out[0][0], 2), 1.0)
        self.assertEqual(round(out[1][1], 2), 5.0)
        self.assertLessEqual(out[0][1], out[1][0])
        self.assertTrue(any("SEM BORDA" in linha for linha in log))

    def test_nao_estica_para_a_voz_do_cue_seguinte(self):
        db = self.voz([(1.0, 2.0), (2.3, 3.0)])
        out, _ = self.m.alinhar(db, [(1.0, 1.8, "a"), (2.3, 3.0, "b")])
        self.assertAlmostEqual(out[0][1], 2.0, places=2)
        self.assertAlmostEqual(out[1][0], 2.3, places=2)

    def test_acha_a_queda_entre_versos_no_canto_continuo(self):
        # caso real (SOS, 1:52): o eco não chega ao silêncio, mas a voz cai de -22 para -40 dB
        db = self.voz([(1.0, 5.0)])
        for k in range(300, 330):
            db[k] = -40.0
        out, _ = self.m.alinhar(db, [(1.0, 2.8, "a"), (3.0, 5.0, "b")])
        self.assertEqual([(round(a, 2), round(b, 2)) for a, b, _ in out], [(1.0, 3.0), (3.3, 5.0)])
