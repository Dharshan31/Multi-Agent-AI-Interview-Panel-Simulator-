# PromptWars Starter

A working AI app skeleton so you're not setting up from zero when the
challenge is revealed. Get this running TONIGHT.

## What each file does
- `app.py` — the actual app (a simple web UI + calls to Gemini)
- `requirements.txt` — list of Python libraries the app needs
- `.env.example` — template for your API key file
- `venv/` — a self-contained Python environment (created below), so
  this project's libraries don't clash with other projects on your PC

## Setup (do this tonight, ~10 minutes)

1. Get a free Gemini API key: https://aistudio.google.com/app/apikey
   (Since the event is Google for Developers branded, Gemini is the
   safe default. If your challenge requires OpenAI/Anthropic instead,
   swap `google-generativeai` for `openai` or `anthropic` in
   requirements.txt and adjust the 3 lines in app.py that call it.)

2. Open this folder in VS Code, then open a terminal (Ctrl+` / Cmd+`)
   and run:
   ```
   python -m venv venv
   ```
   ("venv" = virtual environment — an isolated copy of Python just for
   this project.)

3. Activate it:
   - Windows: `venv\Scripts\activate`
   - Mac/Linux: `source venv/bin/activate`
   You'll know it worked because your terminal prompt will show `(venv)`.

4. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

5. Copy `.env.example` to a new file named `.env`, and paste your real
   API key into it:
   ```
   GEMINI_API_KEY=AIzaSy...your_actual_key
   ```

6. Run it:
   ```
   streamlit run app.py
   ```
   A browser tab opens automatically. Type something, hit Generate.
   If you see a response, your whole pipeline works end to end.

## During the build phase tomorrow
Don't start a new project. Open this one, and only edit the parts in
`app.py` marked `# >>> CHANGE HERE <<<`. Everything else (imports,
API setup, session state, the run loop) already works.
