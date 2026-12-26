# PasswordDomainExpander

- Respond in Russian. Write agent instructions in concise English.
- Use only Python standard library and Tkinter at runtime. Keep builds separate from the application.
- Never add network calls, telemetry, browser integration, or access to saved browser credentials.
- Process only user-selected exports locally. Write credentials only to expressly selected output files. Preserve source files.
- Keep passwords masked by default. Require opt-in editing and explicit confirmation for Apple catalog additions.
- Log aggregate operations only. Use synthetic data for tests.
- Never commit exports, local rules, personal paths, credentials, or build caches.
- Run `python -m unittest discover -s tests -v` after behavior changes.
- Audit source, Git metadata, and release archives before publication.
