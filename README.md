# JazzMix AI

Frontend: `index.html`

MP3 export backend: FastAPI + FFmpeg.

## Deploy
Deploy this repository as a Docker web service on a host that supports Docker. The service exposes `/health` and `POST /api/export`. After deployment, copy the HTTPS service URL into the frontend's backend URL field.

The exporter accepts up to 25 HTTPS audio sources (100 MB each), converts each source to MP3, and concatenates them into one MP3 file. Some audio hosts block server-side downloads or redirects; those sources will fail. Check the original source's license and attribution requirements before reuse.
