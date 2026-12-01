# dinero-simple-shorts

Automated Spanish-language YouTube Shorts pipeline for the channel Dinero Simple (@DineroSimple-l6h): neutral Latin American Spanish money-habits Shorts, 4 per day (cron 05:00, 12:00, 18:00, 21:00 UTC).

Adapted from the MindLoop Facts pipeline. Same build steps: original script from `ideas.json` (exact hooks, RULES_ES applied in `script_generator.py`), TTS voice, 9:16 video with rotating art styles from `styles.json`, YouTube upload, and `style_results.csv` view tracking via `stats.py`.

Uploads stay private until the launch is confirmed (`PRIVACY` repo variable). Secrets needed: YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN, GEMINI_API_KEY. Repo variables: CHANNEL_HANDLE, CHANNEL_ID, PRIVACY.
