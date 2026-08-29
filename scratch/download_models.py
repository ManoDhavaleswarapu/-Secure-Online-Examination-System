import os
import urllib.request

models = [
    "tiny_face_detector_model-weights_manifest.json",
    "tiny_face_detector_model-shard1",
    "face_landmark_68_model-weights_manifest.json",
    "face_landmark_68_model-shard1",
    "face_recognition_model-weights_manifest.json",
    "face_recognition_model-shard1"
]

base_url = "https://raw.githubusercontent.com/justadudewhohacks/face-api.js/master/weights/"
dest_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static", "models"))

os.makedirs(dest_dir, exist_ok=True)

print(f"Downloading models to {dest_dir}...")
for model in models:
    url = base_url + model
    dest_path = os.path.join(dest_dir, model)
    print(f"Downloading {url} -> {dest_path}")
    try:
        # User-Agent header is sometimes needed to avoid 403 on some raw files
        req = urllib.request.Request(
            url, 
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        )
        with urllib.request.urlopen(req) as response:
            with open(dest_path, 'wb') as out_file:
                out_file.write(response.read())
        print("Success")
    except Exception as e:
        print(f"Error downloading {model}: {e}")

print("Done!")
