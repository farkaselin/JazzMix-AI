import ipaddress
import socket
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from urllib.error import HTTPError, URLError

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

app = FastAPI(title="JazzMix AI MP3 Export")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["POST", "GET"], allow_headers=["*"])

class Track(BaseModel):
    title: str = "Jazz recording"
    artist: str = "Unknown artist"
    url: str
    duration: float = 0
    license: str = "Unknown"
    license_url: str = ""
    source: str = ""

class ExportRequest(BaseModel):
    tracks: list[Track] = Field(min_length=1, max_length=25)

def validate_url(value: str) -> str:
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(400, "Only public HTTPS audio URLs are accepted.")
    try:
        for entry in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM):
            if not ipaddress.ip_address(entry[4][0]).is_global:
                raise HTTPException(400, "The audio URL must point to a public server.")
    except OSError:
        raise HTTPException(400, "Could not resolve the audio source.")
    return value

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(newurl, code, "Redirects are not accepted", headers, fp)

def download(url: str, target: Path):
    request = urllib.request.Request(url, headers={"User-Agent": "JazzMixAI/1.0"})
    total = 0
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=35) as response, target.open("wb") as out:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > 100 * 1024 * 1024:
                    raise HTTPException(413, "An audio source exceeds the 100 MB limit.")
                out.write(chunk)
    except HTTPException:
        raise
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise HTTPException(502, f"Could not download an audio source: {exc}")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/api/export")
async def export_mix(request: Request):
    try:
        payload = ExportRequest(**(await request.json()))
    except Exception as exc:
        raise HTTPException(400, f"Invalid export request: {exc}")
    with tempfile.TemporaryDirectory(prefix="jazzmix-") as tmp:
        folder = Path(tmp)
        normalized = []
        for index, track in enumerate(payload.tracks):
            source = folder / f"source_{index}.bin"
            output = folder / f"track_{index:02d}.mp3"
            download(validate_url(track.url), source)
            result = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(source),
                 "-vn", "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame",
                 "-b:a", "192k", str(output)],
                capture_output=True, timeout=180
            )
            source.unlink(missing_ok=True)
            if result.returncode != 0 or not output.exists():
                raise HTTPException(422, f"Could not convert track {index + 1} to MP3.")
            normalized.append(output)

        concat_file = folder / "files.txt"
        concat_file.write_text("".join(f'file "{p}"\n' for p in normalized), encoding="utf-8")
        final_file = folder / "JazzMix_AI_Full_Mix.mp3"
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat",
             "-safe", "0", "-i", str(concat_file), "-c", "copy", str(final_file)],
            capture_output=True, timeout=600
        )
        if result.returncode != 0 or not final_file.exists():
            raise HTTPException(500, "Could not combine the audio tracks.")
        return Response(content=final_file.read_bytes(), media_type="audio/mpeg", headers={"Content-Disposition": 'attachment; filename="JazzMix_AI_Full_Mix.mp3"'})
