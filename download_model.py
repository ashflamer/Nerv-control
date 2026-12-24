"""One-time download of the offline Vosk speech model (~40 MB). After this, Nerv is 100% offline — no API key ever."""
import urllib.request, zipfile, pathlib
URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
DEST = pathlib.Path(__file__).parent / "models"
print(f"Downloading {URL} …")
DEST.mkdir(exist_ok=True)
zip_path = DEST / "model.zip"
urllib.request.urlretrieve(URL, zip_path)
print("Extracting…")
with zipfile.ZipFile(zip_path) as z: z.extractall(DEST)
zip_path.unlink()
print("Done. Nerv can now run fully offline.")
