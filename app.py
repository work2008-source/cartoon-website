
import os
import uuid
import base64
from io import BytesIO
import requests

from flask import Flask, render_template, request, send_file, jsonify
from PIL import Image, ImageOps
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Load private API configuration
load_dotenv()

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
RESULT_FOLDER = "static/results"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(RESULT_FOLDER, exist_ok=True)

app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
CF_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")
CF_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")

CF_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv(
    "GEMINI_IMAGE_MODEL",
    "gemini-3.1-flash-image"
)

ALLOWED = {"jpg", "jpeg", "png", "webp"}


# All available creative styles
STYLE_PROMPTS = {

    "funny": """
    Create a high-quality funny caricature illustration.
    Give the character a playful, humorous expression,
    lively personality and imaginative comic details.
    Keep the person's face recognizable.
    Make it entertaining, polished and colorful.
    """,

    "cartoon": """
    Transform the person into a premium 3D animated
    cartoon character.
    Use expressive eyes, detailed hair, beautiful
    cinematic lighting, smooth materials and rich colors.
    Create a professional animated movie appearance.
    """,

    "anime": """
    Transform the person into a beautifully illustrated
    Japanese anime character.
    Use detailed anime eyes, expressive facial features,
    elegant line art, vibrant colors and cinematic lighting.
    """,

    "comic": """
    Transform the person into a professional comic-book
    illustration.
    Use bold ink outlines, dramatic shading,
    dynamic colors and pop-art visual details.
    """,

    "sketch": """
    Create a highly detailed hand-drawn pencil portrait.
    Use realistic graphite shading, fine pencil strokes,
    artistic texture and beautiful paper details.
    """,

    "pixel": """
    Transform the person into beautiful retro pixel art.
    Use carefully designed pixel blocks, a limited
    color palette and a polished 16-bit game aesthetic.
    """
}


def get_field(obj, name, default=None):
    """Read a field from an SDK object or dictionary."""
    if isinstance(obj, dict):
        return obj.get(name, default)

    return getattr(obj, name, default)


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED
    )




def create_ai_artwork(image_bytes, mime_type, style):

    if not CF_API_TOKEN or not CF_ACCOUNT_ID:
        raise RuntimeError(
            "Cloudflare API token or Account ID missing in .env"
        )

    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{CF_ACCOUNT_ID}/ai/run/{CF_MODEL}"
    )

    prompt = f"""
    You are ARI, a professional AI image transformation artist.

    Transform the uploaded reference photograph into
    a beautiful, high-quality {style} artwork.

    STYLE:
    {STYLE_PROMPTS[style]}

    Preserve recognizable facial identity, natural features,
    hairstyle, skin tone and approximate pose.

    Apply the selected style clearly.
    Create polished, detailed artwork.
    Do not add random people, text or watermarks.
    """

    # Prepare reference image.
    image = Image.open(BytesIO(image_bytes))
    image = ImageOps.exif_transpose(image).convert("RGB")

    # Cloudflare requires reference images smaller than 512x512.
    image.thumbnail((480, 480))

    image_buffer = BytesIO()
    image.save(image_buffer, format="JPEG", quality=90)

    headers = {
        "Authorization": f"Bearer {CF_API_TOKEN}"
    }

    files = {
        "input_image_0": (
            "reference.jpg",
            image_buffer.getvalue(),
            "image/jpeg"
        )
    }

    data = {
        "prompt": prompt,
        "width": "1024",
        "height": "1024"
    }

    response = requests.post(
        url,
        headers=headers,
        files=files,
        data=data,
        timeout=180
    )

    if not response.ok:
        raise RuntimeError(
            f"Cloudflare API error {response.status_code}: "
            f"{response.text[:1500]}"
        )

    result = response.json()

    if not result.get("success"):
        raise RuntimeError(
            f"Cloudflare returned an error: {result.get('errors')}"
        )

    encoded_image = result.get("result", {}).get("image")

    if not encoded_image:
        raise RuntimeError("Cloudflare returned no generated image.")

    return base64.b64decode(encoded_image)



@app.route("/")
def home():
    return render_template("index.html")


@app.route("/transform", methods=["POST"])
def transform():

    if "photo" not in request.files:
        return jsonify(error="Please upload a photo."), 400

    file = request.files["photo"]

    if not file.filename:
        return jsonify(error="No photo selected."), 400

    if not allowed_file(file.filename):
        return jsonify(
            error="Only JPG, PNG and WEBP are supported."
        ), 400

    style = request.form.get("style", "funny")

    if style not in STYLE_PROMPTS:
        return jsonify(error="Invalid art style."), 400

    image_id = uuid.uuid4().hex

    original_path = os.path.join(
        UPLOAD_FOLDER, image_id + ".jpg"
    )

    result_path = os.path.join(
        RESULT_FOLDER, image_id + "_art.png"
    )

    try:

        # Validate and normalize uploaded image
        image = Image.open(file.stream)
        image.load()

        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((2048, 2048))

        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=95)

        image_bytes = buffer.getvalue()

        # Save original privately, outside static/
        image.save(original_path, format="JPEG", quality=95)

        # Actual Gemini image transformation
        generated_bytes = create_ai_artwork(
            image_bytes,
            "image/jpeg",
            style
        )

        # Validate generated image
        generated_image = Image.open(
            BytesIO(generated_bytes)
        )
        generated_image.load()
        generated_image = generated_image.convert("RGB")

        generated_image.save(result_path, format="PNG")

        return jsonify(
            original="/original/" + image_id,
            result="/" + result_path.replace("\\", "/"),
            download="/download/" + image_id
        )

    
    except Exception as error:

        app.logger.exception("ARI ERROR")

        if os.path.exists(original_path):
            os.remove(original_path)

        if os.path.exists(result_path):
            os.remove(result_path)

        return jsonify(
            error=f"{type(error).__name__}: {error}"
        ), 500


@app.route("/original/<image_id>")
def original(image_id):

    if not image_id.isalnum():
        return "Invalid image ID", 400

    path = os.path.join(
        UPLOAD_FOLDER, image_id + ".jpg"
    )

    if not os.path.isfile(path):
        return "Image not found", 404

    return send_file(path, mimetype="image/jpeg")


@app.route("/download/<image_id>")
def download(image_id):

    if not image_id.isalnum():
        return "Invalid image ID", 400

    path = os.path.join(
        RESULT_FOLDER, image_id + "_art.png"
    )

    if not os.path.isfile(path):
        return "Image not found", 404

    return send_file(
        path,
        as_attachment=True,
        download_name="ARI_AI_Artwork.png"
    )


if __name__ == "__main__":
    app.run(debug=True)
