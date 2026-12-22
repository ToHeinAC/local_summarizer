import json

import pytest
from streamlit.testing.v1 import AppTest

from src import app, i18n, usage

APP_FILE = "src/app.py"

FAKE_MODELS = [
    {
        "id": "standard",
        "tag": "gemma4:e4b",
        "label": {"de": "Standard", "en": "Standard"},
        "note": {"de": "ausgewogen", "en": "balanced"},
        "speed": 2,
        "quality": 2,
        "installed": True,
    }
]


GAST_PW = "gast-test-pw"

# A tiny upload for the file_uploader; agent.run is stubbed, so bytes are opaque.
SAMPLE_UPLOAD = ("report.pdf", b"%PDF-1.4 dummy", "application/pdf")


FAKE_GPU_STATUS = {"host": "http://fake-ollama:11434", "pinned": False, "gpu": None,
                    "managed": False, "reason": "test stub"}


@pytest.fixture
def anon(monkeypatch, tmp_path):
    """The app, run offline and signed out, with an isolated user store."""
    monkeypatch.setattr("src.models.annotate_availability", lambda host: FAKE_MODELS)
    monkeypatch.setattr("src.auth.DATA_ROOT", tmp_path)
    monkeypatch.setattr("src.ollama_server.host", lambda: FAKE_GPU_STATUS["host"])
    monkeypatch.setattr("src.ollama_server.status", lambda: FAKE_GPU_STATUS)
    monkeypatch.setattr("src.ollama_server.host_for", lambda tag: FAKE_GPU_STATUS["host"])
    monkeypatch.setattr("src.ollama_server.active_hosts", lambda: set())
    monkeypatch.setenv("SEED_PW_HEIN", "hein-test-pw")
    monkeypatch.setenv("SEED_PW_GAST", GAST_PW)
    return AppTest.from_file(APP_FILE).run()


@pytest.fixture
def at(anon):
    """The app, signed in as the default user."""
    anon.session_state["user"] = "T. Hein"
    return anon.run()


@pytest.fixture
def at_en(at):
    """The app, signed in, switched to English."""
    at.session_state["ui_lang"] = "en"
    return at.run()


def _sign_in(anon, username, password):
    anon.text_input[0].set_value(username)
    anon.text_input[1].set_value(password)
    return next(b for b in anon.button if b.label == "Anmelden").click().run()


def test_signed_out_app_shows_only_the_login_form(anon):
    assert not anon.tabs
    assert [i.label for i in anon.text_input] == ["Benutzername", "Passwort"]


def test_valid_credentials_sign_in(anon):
    at = _sign_in(anon, "Gast", GAST_PW)
    assert at.session_state["user"] == "Gast"
    assert any(b.label == "Zusammenfassen" for b in at.button)


def test_invalid_credentials_are_rejected(anon):
    at = _sign_in(anon, "Gast", "wrong")
    assert "user" not in at.session_state
    assert at.error[0].value == "Benutzername oder Passwort ist ungültig."


def test_logout_clears_the_session(at):
    at.session_state["summary"] = "## Overview\nHi"
    at.run()
    next(b for b in at.button if b.label == "Abmelden").click().run()
    assert "user" not in at.session_state
    assert "summary" not in at.session_state
    assert at.text_input[0].label == "Benutzername"


def test_stars():
    assert app._stars(3) == "★★★"
    assert app._stars(1) == "★☆☆"


def test_accepted_formats():
    assert app.ACCEPTED == ["pdf", "docx", "txt", "md"]


def test_config_loaded():
    assert app.CFG.app_port == 8530


def test_advanced_options_shows_the_gpu_pin_status(at):
    assert any("test stub" in c.value for c in at.sidebar.caption)


def test_summarize_uses_the_resolved_ollama_host(at, monkeypatch):
    calls = {}
    monkeypatch.setattr("src.agent.run", lambda **kw: calls.update(kw) or "# ok")
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    next(b for b in at.button if b.label == "Zusammenfassen").click().run()
    assert calls["host"] == FAKE_GPU_STATUS["host"]


def test_theme_css_available_to_ui():
    assert "<style>" in app.theme.build_css()


def test_single_window_has_no_tabs(at):
    assert not at.tabs


def test_sidebar_has_no_selectbox_or_radio(at):
    """Model, language and template all live in the main panel; the app is
    summarization only, so the sidebar offers no section choice either."""
    assert not at.sidebar.selectbox
    assert not at.sidebar.radio


def test_main_panel_offers_model_language_and_template(at):
    labels = [s.label for s in at.selectbox]
    assert "Modell" in labels
    assert "Sprache der Zusammenfassung" in labels
    assert "Vorlage" in labels


def test_summarize_disabled_without_an_upload(at):
    button = next(b for b in at.button if b.label == "Zusammenfassen")
    assert button.disabled


def test_summarize_enabled_after_an_upload(at):
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    button = next(b for b in at.button if b.label == "Zusammenfassen")
    assert not button.disabled


def test_summarize_converts_and_summarizes_in_one_pass(at, monkeypatch):
    """One click converts the file (fast/plain) and summarizes it."""
    calls = {}

    def fake_run(**kwargs):
        calls.update(kwargs)
        return "## Overview\nDone."

    monkeypatch.setattr("src.agent.run", fake_run)
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    next(b for b in at.button if b.label == "Zusammenfassen").click().run()

    assert calls["filename"] == "report.pdf"
    assert calls["data"] == b"%PDF-1.4 dummy"
    assert calls["fast"] is True
    assert "text" not in calls
    assert at.session_state["summary"] == "## Overview\nDone."
    assert {d.label for d in at.download_button} == {
        ".md herunterladen",
        ".docx herunterladen",
        ".pdf herunterladen",
    }


def test_summarize_routes_the_model_to_its_daemon_and_frees_the_other(at, monkeypatch):
    """A model too big for one card runs on the split daemon; the pinned one is emptied."""
    calls, unloaded = {}, []
    monkeypatch.setattr("src.ollama_server.host_for", lambda tag: f"http://split/{tag}")
    monkeypatch.setattr("src.ollama_server.active_hosts",
                        lambda: {"http://pinned", "http://split/gemma4:e4b"})
    monkeypatch.setattr("src.ollama_client.unload_all", lambda host: unloaded.append(host) or [])
    monkeypatch.setattr("src.agent.run", lambda **kw: calls.update(kw) or "# ok")
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    next(b for b in at.button if b.label == "Zusammenfassen").click().run()
    assert calls["host"] == "http://split/gemma4:e4b"
    assert unloaded == ["http://pinned"]


def test_precision_selectbox_switches_to_the_per_page_rewrite(at, monkeypatch):
    """Choosing the precise option asks the agent for the LLM-Markdown pass (fast=False)."""
    calls = {}

    def fake_run(**kwargs):
        calls.update(kwargs)
        # Mirror agent.run: a (summary, markdown) tuple when return_markdown=True.
        if kwargs.get("return_markdown"):
            return "## Overview\nDone.", "# Nice Doc\n\nBody."
        return "## Overview\nDone."

    monkeypatch.setattr("src.agent.run", fake_run)
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    next(s for s in at.selectbox if s.label == "Präzision").set_value(True).run()
    next(b for b in at.button if b.label == "Zusammenfassen").click().run()

    assert calls["fast"] is False
    assert calls["return_markdown"] is True
    assert at.session_state["converted_md"] == "# Nice Doc\n\nBody."
    # The generated document Markdown is offered as its own download.
    labels = {d.label for d in at.download_button}
    assert "Erzeugtes Markdown herunterladen (.md)" in labels


def test_focus_expander_is_optional_and_reaches_the_agent(at, monkeypatch):
    """An optional focus (question or direction) steers the summary; default empty."""
    calls = {}
    monkeypatch.setattr("src.agent.run", lambda **kw: calls.update(kw) or "# ok")
    assert any("Fokus" in e.label for e in at.expander)
    focus = next(a for a in at.text_area if a.label == "Fokus der Zusammenfassung")
    assert focus.value == ""
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    next(b for b in at.button if b.label == "Zusammenfassen").click().run()
    assert calls["focus"] == ""

    focus.set_value("Welche Kosten entstehen?").run()
    next(b for b in at.button if b.label == "Zusammenfassen").click().run()
    assert calls["focus"] == "Welche Kosten entstehen?"


def test_fast_mode_has_no_generated_markdown_download(at, monkeypatch):
    """The generated-Markdown download only appears for the precise option."""
    monkeypatch.setattr("src.agent.run", lambda **kw: "## Overview\nDone.")
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    next(b for b in at.button if b.label == "Zusammenfassen").click().run()

    assert at.session_state["converted_md"] is None
    labels = {d.label for d in at.download_button}
    assert "Erzeugtes Markdown herunterladen (.md)" not in labels


def test_downloads_render_from_a_stored_summary(at):
    at.session_state["summary"] = "## Overview\nHi"
    at.run()
    assert {d.label for d in at.download_button} == {
        ".md herunterladen",
        ".docx herunterladen",
        ".pdf herunterladen",
    }


# --- GUI language toggle ----------------------------------------------------


def test_gui_language_defaults_to_german(at):
    assert at.session_state["ui_lang"] == "de"
    assert next(b for b in at.sidebar.button if b.key == "lang_btn").label == "🌐 English"


def test_toggle_button_switches_the_gui_to_english(at):
    at = next(b for b in at.sidebar.button if b.key == "lang_btn").click().run()
    assert at.session_state["ui_lang"] == "en"
    assert any(b.label == "Summarize" for b in at.button)
    assert next(b for b in at.sidebar.button if b.key == "lang_btn").label == "🌐 Deutsch"


def test_english_gui_translates_every_surface(at_en):
    assert not at_en.sidebar.selectbox
    assert {"Model", "Summary language", "Template"} <= {s.label for s in at_en.selectbox}
    assert any(b.label == "Summarize" for b in at_en.button)
    assert any(b.label == "Logout" for b in at_en.button)


def test_toggle_survives_logout(at_en):
    """A shared machine keeps the chosen language, but drops the user's data."""
    at_en.session_state["summary"] = "## Overview\nHi"
    at_en.run()
    at_en = next(b for b in at_en.button if b.label == "Logout").click().run()
    assert "user" not in at_en.session_state
    assert "summary" not in at_en.session_state
    assert at_en.session_state["ui_lang"] == "en"
    assert at_en.text_input[0].label == "Username"


def test_summarize_passes_the_gui_language_to_the_agent(at_en, monkeypatch):
    """Progress labels are built in the agent layer, so it needs the GUI language."""
    calls = {}
    monkeypatch.setattr("src.agent.run", lambda **kw: calls.update(kw) or "# ok")
    at_en.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    next(b for b in at_en.button if b.label == "Summarize").click().run()
    assert calls["ui_lang"] == "en"


def test_every_summary_language_has_a_name_in_both_guis():
    """format_func indexes LANGUAGE_NAMES directly, so a gap is a KeyError."""
    assert set(i18n.LANGUAGE_NAMES) == set(app.LANGUAGE_LABELS)
    for names in i18n.LANGUAGE_NAMES.values():
        assert set(names) == set(i18n.LANGUAGES)


# --- usage log and statistics -----------------------------------------------


def _events(tmp_path):
    return usage.read_events(tmp_path)


def test_login_attempts_and_logout_are_logged(anon, tmp_path):
    _sign_in(anon, "Gast", "wrong")
    at = _sign_in(anon, "Gast", GAST_PW)
    next(b for b in at.button if b.label == "Abmelden").click().run()
    events = _events(tmp_path)
    assert [(e["event"], e["user"]) for e in events] == [
        ("login_failed", "Gast"),
        ("login_ok", "Gast"),
        ("logout", "Gast"),
    ]
    assert events[1]["session"]
    assert events[1]["session"] == events[2]["session"]
    assert GAST_PW not in json.dumps(events)
    assert "wrong" not in json.dumps(events)


def test_jobs_and_downloads_are_logged_without_the_file_name(at, monkeypatch, tmp_path):
    monkeypatch.setattr("src.agent.run", lambda **kw: "## Overview\nDone.")
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    next(b for b in at.button if b.label == "Zusammenfassen").click().run()
    next(d for d in at.download_button if d.label == ".docx herunterladen").click().run()
    start, end, download = _events(tmp_path)
    assert (start["event"], start["user"]) == ("job_start", "T. Hein")
    assert start["model"] == "gemma4:e4b"
    assert (start["file_type"], start["precise"]) == ("pdf", False)
    assert start["size_kb"] >= 0
    assert {"language", "template"} <= set(start)
    assert (end["event"], end["status"]) == ("job_end", "ok")
    assert end["duration_s"] >= 0
    assert (download["event"], download["format"]) == ("download", "docx")
    assert "report" not in json.dumps(_events(tmp_path))


def test_failed_jobs_are_logged(at, monkeypatch, tmp_path):
    def broken(**kw):
        raise RuntimeError("kaputt")

    monkeypatch.setattr("src.agent.run", broken)
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()
    next(b for b in at.button if b.label == "Zusammenfassen").click().run()
    assert [e["status"] for e in _events(tmp_path) if e["event"] == "job_end"] == ["error"]


def _seed_log(tmp_path):
    for user, event, fields in [
        ("T. Hein", "login_ok", {}),
        ("Gast", "job_start", {}),
        ("Gast", "job_end", {"status": "ok", "duration_s": 90.0}),
        ("x", "login_failed", {}),
    ]:
        usage.log_event(tmp_path, event, user, **fields)


def test_usage_statistics_are_for_t_hein_only(anon, tmp_path):
    _seed_log(tmp_path)
    anon.session_state["user"] = "Gast"
    assert "Nutzungsstatistik" not in [e.label for e in anon.run().expander]
    anon.session_state["user"] = "T. Hein"
    at = anon.run()
    assert "Nutzungsstatistik" in [e.label for e in at.expander]
    assert at.get("plotly_chart")
    assert {m.label for m in at.metric} >= {"Aktive Benutzer", "Aufträge"}
    assert any("Gast" in str(df.value) for df in at.dataframe)
    at.select_slider(key="stats_period").set_value("period_week").run()
    at.selectbox(key="stats_metric").set_value("minutes").run()
    at.toggle(key="stats_by_user").set_value(False).run()
    assert not at.exception
    assert at.get("plotly_chart")


def test_usage_statistics_without_a_log_say_so(at):
    assert any("Noch keine Nutzungsdaten" in i.value for i in at.info)


def _summarize_button(at):
    return next(b for b in at.button if b.label == "Zusammenfassen")


def test_upload_check_says_a_summary_is_possible(at):
    at.file_uploader[0].set_value(("r.txt", b"Ein kurzer Bericht. " * 50, "text/plain")).run()
    assert any("möglich" in s.value for s in at.success)
    assert not _summarize_button(at).disabled


def test_upload_check_blocks_a_document_without_text(at):
    at.file_uploader[0].set_value(("r.txt", b"   ", "text/plain")).run()
    assert any("nicht möglich" in e.value for e in at.error)
    assert _summarize_button(at).disabled


def test_upload_check_warns_when_notes_must_be_merged(at, monkeypatch):
    monkeypatch.setattr("src.agent.plan", lambda chars, tag: {"parts": 9, "reduce": True})
    at.file_uploader[0].set_value(("r.txt", b"Text. " * 50, "text/plain")).run()
    assert any("9 Teile" in w.value for w in at.warning)
    assert not _summarize_button(at).disabled


def test_upload_check_does_not_block_an_unreadable_file(at):
    at.file_uploader[0].set_value(SAMPLE_UPLOAD).run()  # not a real PDF
    assert any("nicht geprüft" in i.value for i in at.info)
    assert not _summarize_button(at).disabled
