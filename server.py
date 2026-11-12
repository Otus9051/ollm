"""
Server runners (Waitress, Gunicorn, Flask dev server) and CLI argument dispatcher.
"""

import sys
import argparse
from config import (
    DEFAULT_HOST, DEFAULT_PORT, DEFAULT_THREADS, DEFAULT_WORKERS,
    SERVER_MODE, WSGI_SERVER
)


def print_startup_banner():
    """Prints diagnostic status of optional acceleration libraries on server startup."""
    from services.morphology import has_morphology_analyzer
    from services.tts import has_edge_tts_available
    from services.providers import has_json_repair_available

    if has_morphology_analyzer():
        print("✓ Local pymorphy3 morphology analyzer initialized.")
    else:
        print("! pymorphy3 not available.")

    if has_edge_tts_available():
        print("✓ Edge Neural TTS engine ready.")
    else:
        print("! edge_tts not available.")

    if has_json_repair_available():
        print("✓ json_repair auto-healing parser ready.")


def run_waitress(wsgi_app, host: str, port: int, threads: int):
    """Run application using Waitress WSGI server."""
    try:
        from waitress import serve
    except ImportError:
        print("\n[Error] 'waitress' is not installed.")
        print("To run in production mode with Waitress, install it via:")
        print("    pip install waitress")
        print("or:")
        print("    pip install -r requirements.txt\n")
        sys.exit(1)

    print_startup_banner()
    print(f"Starting OLLM in Production mode (Waitress WSGI, threads={threads}) on http://{host}:{port}")
    if host == '0.0.0.0':
        print(f" * Local access: http://127.0.0.1:{port}")
    serve(wsgi_app, host=host, port=port, threads=threads)


def run_gunicorn(wsgi_app, host: str, port: int, workers: int, threads: int):
    """Run application using Gunicorn WSGI server."""
    try:
        from gunicorn.app.base import BaseApplication
    except ImportError:
        print("\n[Error] 'gunicorn' is not installed.")
        print("To run in production mode with Gunicorn, install it via:")
        print("    pip install gunicorn")
        print("or:")
        print("    pip install -r requirements.txt\n")
        sys.exit(1)

    class StandaloneGunicornApplication(BaseApplication):
        def __init__(self, application, options=None):
            self.options = options or {}
            self.application = application
            super().__init__()

        def load_config(self):
            config = {
                key: value
                for key, value in self.options.items()
                if key in self.cfg.settings and value is not None
            }
            for key, value in config.items():
                self.cfg.set(key.lower(), value)

        def load(self):
            return self.application

    options = {
        'bind': f"{host}:{port}",
        'workers': workers,
        'threads': threads,
        'accesslog': '-',
        'errorlog': '-',
    }
    print_startup_banner()
    print(f"Starting OLLM in Production mode (Gunicorn WSGI, workers={workers}, threads={threads}) on http://{host}:{port}")
    if host == '0.0.0.0':
        print(f" * Local access: http://127.0.0.1:{port}")
    StandaloneGunicornApplication(wsgi_app, options).run()


def main(app):
    """CLI entrypoint to parse arguments and start the selected WSGI server."""
    parser = argparse.ArgumentParser(
        description="OLLM — Otus' Languages Learned from Music Web Server",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    parser.add_argument(
        '--prod', '--production',
        dest='production',
        action='store_true',
        help='Run in production mode using a production WSGI server (Waitress/Gunicorn)'
    )
    parser.add_argument(
        '--server',
        choices=['auto', 'waitress', 'gunicorn', 'flask'],
        default=WSGI_SERVER,
        help="WSGI server backend to use ('waitress', 'gunicorn', 'flask', or 'auto')"
    )
    parser.add_argument(
        '--host',
        default=DEFAULT_HOST,
        help='Host interface to bind to'
    )
    parser.add_argument(
        '--port',
        type=int,
        default=DEFAULT_PORT,
        help='Port to bind to'
    )
    parser.add_argument(
        '--threads',
        type=int,
        default=DEFAULT_THREADS,
        help='Number of worker threads (for Waitress/Gunicorn)'
    )
    parser.add_argument(
        '--workers',
        type=int,
        default=DEFAULT_WORKERS,
        help='Number of worker processes (for Gunicorn)'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable Flask debug mode with live reload (development server, loopback host only)'
    )

    args = parser.parse_args()

    # Determine server choice
    env_prod = SERVER_MODE.lower() in ('prod', 'production')
    is_prod = args.production or env_prod

    server_choice = args.server
    if not server_choice:
        if is_prod:
            server_choice = 'auto'
        else:
            server_choice = 'flask'

    if server_choice == 'auto':
        # Prefer waitress for seamless cross-platform threading, fallback to gunicorn
        try:
            import waitress  # noqa: F401
            server_choice = 'waitress'
        except ImportError:
            try:
                import gunicorn  # noqa: F401
                server_choice = 'gunicorn'
            except ImportError:
                server_choice = 'waitress'

    if server_choice == 'waitress':
        run_waitress(app, host=args.host, port=args.port, threads=args.threads)
    elif server_choice == 'gunicorn':
        run_gunicorn(app, host=args.host, port=args.port, workers=args.workers, threads=args.threads)
    else:
        debug_mode = bool(args.debug)
        if debug_mode and args.host not in ('127.0.0.1', 'localhost', '::1'):
            print("[Error] Refusing to start the Flask debugger on a non-loopback host: it allows")
            print("        remote code execution. Drop --debug, or use --host 127.0.0.1.")
            sys.exit(1)
        print_startup_banner()
        print(f"Starting OLLM (Otus' Languages Learned from Music) on http://{args.host}:{args.port} (Development mode)")
        print("Tip: Add --debug for live reload, or --prod for a production WSGI server.")
        app.run(host=args.host, port=args.port, debug=debug_mode)
