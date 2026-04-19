import os

from django.apps import AppConfig


class InscripcionesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'inscripciones'

    def ready(self):
        # Django's dev reloader calls ready() in both parent and child.
        # Only run sync in child (RUN_MAIN=true) to avoid SQLite locks.
        # In production (gunicorn) RUN_MAIN is never set → always run.
        run_main = os.environ.get("RUN_MAIN")
        if run_main is not None and run_main != "true":
            return  # parent process of dev reloader — skip

        import threading

        def _deferred_sync():
            from inscripciones.sync import pull_from_supabase, start_sync_loop
            pull_from_supabase()
            start_sync_loop()

        # Defer so Django is fully initialized before we hit the DB
        t = threading.Timer(2, _deferred_sync)
        t.daemon = True
        t.start()
