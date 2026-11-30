# PhytoSense AI – Online AI build

A mobile-first agricultural screening PWA with:
- Mobile camera / gallery plant-photo input
- AI screening for visible plant diseases and physiological disorders
- Mobile microphone recording / audio upload
- AI screening for insect-like acoustic activity
- FastAPI backend for Render; Gemini API key stays on the server
- Evidence, possible causes, cautious recommendations and follow-up checks

## Important capability boundary

This build uses Google's Gemini multimodal model (`gemini-3.8-flash`) through the Gemini API to interpret uploaded images and audio. It is a **general multimodal AI screening system**, not a dedicated, field-validated plant pathology classifier or insect-species classifier.

It can suggest visible disease/disorder patterns and describe likely insect-like sounds, but it cannot confirm pathogens, nutrient deficiencies, or exact insect species from every sample. A leaf photo cannot replace soil/tissue tests or laboratory diagnosis. Phone microphones may not capture ultrasonic insect activity. The confidence value is a rough model estimate, not a calibrated accuracy probability. Do not make pesticide, fertilizer, or crop-loss decisions based only on the output.

For a research-grade release, train/evaluate crop-specific image classifiers on field images from the target region and insect acoustic classifiers on locally labelled recordings, then compare them against the multimodal model.

## Folder structure
- Website files (`index.html`, `app.js`, `styles.css`, etc.) are in the repository root for GitHub Pages.
- `backend/` contains the FastAPI cloud service for Render.
- `render.yaml` is at repository root for Render Blueprint deployment.

## Step 1 – Create a Gemini API key
1. Open Google AI Studio: https://aistudio.google.com/app/apikey
2. Sign in with your Google account and create an API key.
3. Copy it privately. Do not send it in chat, do not put it in `app.js`, and do not commit it to GitHub.
4. Google offers a free tier with limited model access/quotas. On the free tier, submitted content may be used to improve Google's products; review Google's current terms before uploading sensitive farm or personal images. See https://ai.google.dev/gemini-api/docs/pricing.

## Step 2 – Upload this ZIP to GitHub
1. Create a repository named `PhytoSense_AI`.
2. Extract this ZIP and upload all its contents to the repository root. Keep the `backend` folder and root `render.yaml`.
3. Commit the files to the `main` branch.

## Step 3 – Deploy the backend on Render
1. Open https://render.com and sign in.
2. Select **New → Blueprint** and connect the GitHub repository. Render reads the root `render.yaml`.
3. After the service is created, open its **Environment** settings and add:
   - `GEMINI_API_KEY` = the secret key created in AI Studio
   - `GEMINI_MODEL` = `gemini-3.8-flash`
   - `ALLOWED_ORIGINS` = `*` for initial testing (restrict to your GitHub Pages origin before public production use)
4. Save changes and redeploy.
5. Open `https://YOUR-RENDER-SERVICE.onrender.com/health`.
6. Confirm the JSON says `"ok": true` and `"cloud_ai_configured": true`.

Never put the Gemini key in GitHub Pages. Only the backend environment variable should contain it.

## Step 4 – Deploy the website on GitHub Pages
1. In GitHub, open repository **Settings → Pages**.
2. Under Build and deployment choose **Deploy from a branch**.
3. Choose branch `main` and folder `/ (root)`.
4. Save and wait for the Pages URL.
5. Open the generated HTTPS website on your Android phone. Camera and microphone access require HTTPS.

## Step 5 – Connect website to Render
1. Open the website on your phone.
2. Scroll to **Connect cloud AI backend**.
3. Enter your Render service URL, for example `https://phytosense-ai-api.onrender.com`.
4. Tap **Save connection**, then **Test connection**.
5. It should say the backend and Gemini API key are configured.

## Step 6 – Test both AI paths
### Plant image
- Select the crop, take a clear photo of one affected leaf in daylight, and tap Analyze.
- Try both a close-up and a whole-plant photo.
- Review possible causes, visible evidence and follow-up checks.

### Insect audio
- Record 10–20 seconds in a quiet crop area, or upload WAV/MP3/OGG/WebM audio.
- Avoid wind, traffic and people speaking.
- Review the likely acoustic group and uncertainty.

## Troubleshooting
- **Backend online, key missing:** add `GEMINI_API_KEY` in Render Environment and redeploy.
- **API key rejected:** create a new key in AI Studio and update Render Environment.
- **Quota / 429:** wait, check your AI Studio quota, or enable billing if appropriate.
- **CORS error:** set `ALLOWED_ORIGINS` to the exact GitHub Pages origin, e.g. `https://USERNAME.github.io`.
- **No camera/microphone permission:** open the site in Chrome over HTTPS and allow access.
- **Model unavailable:** check the current Gemini model name and access in AI Studio; update `GEMINI_MODEL` in Render.

## Privacy and production hardening
- Media is sent only when the user taps Analyze.
- This backend does not intentionally save uploaded media to disk or a database.
- The backend forwards image/audio bytes to Google's Gemini API for analysis.
- Add authentication, per-user quotas, abuse protection, monitoring, data-retention notices and a restrictive CORS allowlist before public release.
- The included rate limiter is a lightweight prototype guard, not a production security system.
