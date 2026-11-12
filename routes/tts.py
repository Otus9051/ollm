"""
Audio streaming route for neural and standard TTS.
"""

from flask import Blueprint, request, jsonify, Response
from services.tts import generate_audio

tts_bp = Blueprint('tts', __name__)


@tts_bp.route('/api/tts')
def tts_stream():
    text = request.args.get('text', '').strip()
    lang = request.args.get('lang', 'Russian').strip()
    voice_req = request.args.get('voice', '').strip()

    if not text:
        return jsonify({"error": "No text provided"}), 400

    audio_bytes, err = generate_audio(text=text, lang=lang, voice_req=voice_req)
    if audio_bytes:
        # The same text + voice always yields the same clip, so let the browser keep it.
        return Response(audio_bytes, mimetype="audio/mpeg", headers={"Cache-Control": "private, max-age=604800"})

    return jsonify({"error": err or "TTS synthesis failed"}), 500
