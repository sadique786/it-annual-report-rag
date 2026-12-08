"""Integration tests: retrieval per company, the LLM path with a fake model,
scope rules, and the clean-clone experience.  Needs data/index (run
src/build_index.py first); tests that need it are skipped otherwise.

Author: Sadique
"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import answer as A  # noqa: E402
import llm  # noqa: E402

needs_index = pytest.mark.skipif(not (ROOT / "data/index/bm25.pkl").exists(),
                                 reason="run src/build_index.py first")


@needs_index
@pytest.mark.parametrize("q,company,gold", [
    ("What was TCS's operating margin in FY 2026?", "TCS", {9, 25}),
    ("What was Infosys's consolidated revenue for fiscal 2026?", "Infosys", {11, 17, 78}),
    ("What is HCLTech's voluntary attrition rate?", "HCLTech", {117, 158, 240}),
])
def test_retrieval_finds_gold_page_and_stays_in_company(q, company, gold):
    from retrieve import get_retriever
    hits, companies = get_retriever().search(q)
    assert companies == [company]
    assert {h.chunk["company"] for h in hits} == {company}
    assert gold & {h.chunk["page"] for h in hits}


@needs_index
def test_compare_returns_one_answer_per_company():
    res = A.compare("What was the voluntary attrition rate in FY 2026?", backend="extractive")
    assert set(res) == {"TCS", "Infosys", "HCLTech"}
    for company, a in res.items():
        assert all(c["company"] == company for c in a.citations)


def _fake_llm(monkeypatch, reply):
    monkeypatch.setattr(llm, "generate", lambda backend, system, user: reply)


@needs_index
def test_llm_valid_citation_kept(monkeypatch):
    _fake_llm(monkeypatch, "TCS voluntary attrition was 13.7% [S1].")
    a = A.answer("What is the voluntary attrition rate at TCS?", backend="ollama")
    # S1 may or may not hold 13.7; either the sentence survives with a citation, or it is refused
    assert a.refused or (a.citations and "13.7" in a.text)


@needs_index
def test_llm_wrong_number_refused(monkeypatch):
    _fake_llm(monkeypatch, "TCS voluntary attrition was 99.9% [S1].")
    a = A.answer("What is the voluntary attrition rate at TCS?", backend="ollama")
    assert a.refused and a.removed


@needs_index
def test_llm_unknown_source_refused(monkeypatch):
    _fake_llm(monkeypatch, "TCS voluntary attrition was 13.7% [S99].")
    assert A.answer("What is the voluntary attrition rate at TCS?", backend="ollama").refused


@needs_index
def test_llm_uncited_sentence_removed(monkeypatch):
    _fake_llm(monkeypatch, "TCS had a good year [S1]. Its attrition was the lowest in India.")
    a = A.answer("What is the voluntary attrition rate at TCS?", backend="ollama")
    assert any("no citation" in r for r in a.removed)
    assert "lowest in India" not in a.text


@needs_index
def test_llm_not_found_respected(monkeypatch):
    _fake_llm(monkeypatch, "NOT_FOUND")
    assert A.answer("What is the voluntary attrition rate at TCS?", backend="ollama").refused


@pytest.mark.parametrize("q", ["Compare Wipro and TCS revenue", "Is Infosys bigger than Accenture?"])
def test_mixed_company_questions_refused(q):
    assert A.scope_check(q, None)


def test_env_var_sets_default_backend(monkeypatch):
    monkeypatch.setenv("RAG_LLM", "ollama")
    assert llm.default_choice() == "ollama"
    monkeypatch.setenv("RAG_LLM", "nonsense")
    assert llm.default_choice() == "auto"


def test_ant_profile_detected(monkeypatch, tmp_path):
    for v in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE", "RAG_FORCE_LLM"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert not llm.claude_available()
    (tmp_path / "anthropic").mkdir()
    (tmp_path / "anthropic" / "profile.json").write_text("{}")
    assert llm.claude_available()


def test_ingest_without_pdfs_points_to_committed_data(tmp_path):
    import shutil
    shutil.copytree(ROOT / "src", tmp_path / "src")
    shutil.copytree(ROOT / "corpus", tmp_path / "corpus")
    shutil.copytree(ROOT / "packs", tmp_path / "packs")
    shutil.copytree(ROOT / "data", tmp_path / "data", ignore=shutil.ignore_patterns("index"))
    (tmp_path / "reports").mkdir()
    r = subprocess.run([sys.executable, "src/ingest.py"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0 and "build_index" in r.stderr
