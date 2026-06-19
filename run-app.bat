@echo off
REM RFPeer — double-click launcher for the Streamlit UI.
REM Requires uv (https://docs.astral.sh/uv/). Installs deps on first run.
cd /d "%~dp0"

REM Skip Streamlit's one-time "enter your email" prompt by pre-seeding an empty
REM credentials file (only if the user doesn't already have one).
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
    if not exist "%USERPROFILE%\.streamlit" mkdir "%USERPROFILE%\.streamlit"
    > "%USERPROFILE%\.streamlit\credentials.toml" echo [general]
    >> "%USERPROFILE%\.streamlit\credentials.toml" echo email = ""
)

echo Starting RFPeer... a browser tab will open shortly.
uv run streamlit run app.py
pause
