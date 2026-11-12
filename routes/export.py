"""
Standalone publication HTML export route.
"""

import urllib.parse
from flask import Blueprint, request, Response
from services.exporter import build_standalone_html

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
        theme=theme
    )

    safe_title = urllib.parse.quote(title_orig.replace(' ', '_'))
    return Response(
        html_content,
        mimetype="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=\"breakdown.html\"; filename*=UTF-8''{safe_title}_breakdown.html"
        }
    )
