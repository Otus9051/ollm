"""
Standalone publication HTML export route.
"""

import urllib.parse
from flask import Blueprint, request, Response, jsonify
from services.exporter import build_standalone_html
from services.anki import build_apkg, build_tsv, has_genanki
from services.tts import generate_audio

export_bp = Blueprint('export', __name__)


@export_bp.route('/api/export-html', methods=['POST'])
def export_html_endpoint():
    req_data = request.get_json() or {}
    song_title = req_data.get('songTitle') if isinstance(req_data.get('songTitle'), dict) else {}
    artist = req_data.get('artist') if isinstance(req_data.get('artist'), dict) else {}
    title_orig = str(song_title.get('orig') or 'Lyric Breakdown')
    title_en = str(song_title.get('en') or '')
    artist_orig = str(artist.get('orig') or '')
    sections = req_data.get('sections', [])
    case_glossary = req_data.get('caseGlossary', [])
    cultural_context = req_data.get('culturalContext', '')
    theme = req_data.get('theme', 'dark')

    html_content = build_standalone_html(
        title_orig=title_orig,
        title_en=title_en,
        artist_orig=artist_orig,
        sections=sections,
        case_glossary=case_glossary,
        cultural_context=cultural_context,
        theme=theme,
        summary=str(req_data.get('summary') or ''),
        themes=req_data.get('themes')
    )

    safe_title = urllib.parse.quote(title_orig.replace(' ', '_'))
    return Response(
        html_content,
        mimetype="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=\"breakdown.html\"; filename*=UTF-8''{safe_title}_breakdown.html"
        }
    )


@export_bp.route('/api/export-anki', methods=['POST'])
def export_anki_endpoint():
    """
    Anki export. Returns an .apkg deck with line audio when genanki is
    installed; otherwise (or with ?format=tsv) a tab-separated text file.
    """
    req_data = request.get_json() or {}
    song_title = req_data.get('songTitle') if isinstance(req_data.get('songTitle'), dict) else {}
    safe_title = urllib.parse.quote(str(song_title.get('orig') or 'song').replace(' ', '_'))
    if not req_data.get('keyVocabulary'):
        return jsonify({"error": "This translation has no key vocabulary to export."}), 400

    if has_genanki and request.args.get('format') != 'tsv':
        language = str(req_data.get('language') or 'Russian')
        voice = str(req_data.get('voice') or '')

        def audio_for_line(text):
            audio, _err = generate_audio(text=text, lang=language, voice_req=voice)
            return audio

        package = build_apkg(req_data, audio_for_line=audio_for_line)
        return Response(
            package,
            mimetype="application/octet-stream",
            headers={"Content-Disposition": f"attachment; filename=\"deck.apkg\"; filename*=UTF-8''{safe_title}_anki.apkg"}
        )

    return Response(
        build_tsv(req_data),
        mimetype="text/tab-separated-values; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=\"deck.tsv\"; filename*=UTF-8''{safe_title}_anki.tsv"}
    )
