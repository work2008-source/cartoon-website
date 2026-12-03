
const photoInput = document.getElementById("photoInput");
const uploadBox = document.getElementById("uploadBox");

const previewSection = document.getElementById("previewSection");
const originalPreview = document.getElementById("originalPreview");
const cartoonPreview = document.getElementById("cartoonPreview");

const transformBtn = document.getElementById("transformBtn");
const downloadBtn = document.getElementById("downloadBtn");

const message = document.getElementById("message");
const resultPlaceholder = document.getElementById("resultPlaceholder");

const styleSelect = document.getElementById("styleSelect");

let selectedFile = null;
let previewURL = null;


// VALIDATE IMAGE
function validateFile(file) {

    const allowedTypes = [
        "image/jpeg",
        "image/png",
        "image/webp"
    ];

    if (!allowedTypes.includes(file.type)) {
        message.textContent = "Please select JPG, PNG or WEBP.";
        return false;
    }

    if (file.size > 10 * 1024 * 1024) {
        message.textContent = "Maximum image size is 10 MB.";
        return false;
    }

    return true;
}


// HANDLE IMAGE
function handleImage(file) {

    if (!file || !validateFile(file)) {
        return;
    }

    selectedFile = file;

    if (previewURL) {
        URL.revokeObjectURL(previewURL);
    }

    previewURL = URL.createObjectURL(file);

    originalPreview.src = previewURL;

    previewSection.style.display = "grid";

    cartoonPreview.style.display = "none";
    cartoonPreview.removeAttribute("src");

    resultPlaceholder.style.display = "block";

    transformBtn.disabled = false;

    downloadBtn.hidden = true;

    message.textContent = "Photo uploaded successfully!";

}


// FILE SELECTION
photoInput.addEventListener("change", function () {

    handleImage(this.files[0]);

});


// DRAG AND DROP
uploadBox.addEventListener("dragover", function (event) {

    event.preventDefault();

    uploadBox.classList.add("dragging");

});


uploadBox.addEventListener("dragleave", function () {

    uploadBox.classList.remove("dragging");

});


uploadBox.addEventListener("drop", function (event) {

    event.preventDefault();

    uploadBox.classList.remove("dragging");

    handleImage(event.dataTransfer.files[0]);

});


// GEMINI AI TRANSFORMATION
transformBtn.addEventListener("click", async function () {

    if (!selectedFile) {
        message.textContent = "Please upload a photo first.";
        return;
    }

    transformBtn.disabled = true;

    transformBtn.textContent = "✦ ARI IS CREATING...";

    message.textContent =
        "Connecting to Gemini AI. Creating your artwork...";

    downloadBtn.hidden = true;

    resultPlaceholder.style.display = "block";

    const formData = new FormData();

    formData.append("photo", selectedFile);

    formData.append(
        "style",
        styleSelect.value
    );

    try {

        const response = await fetch("/transform", {
            method: "POST",
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "AI transformation failed.");
        }

        cartoonPreview.onload = function () {

            cartoonPreview.style.display = "block";

            resultPlaceholder.style.display = "none";

        };

        cartoonPreview.onerror = function () {

            message.textContent = "Could not load generated artwork.";

        };

        cartoonPreview.src = data.result + "?t=" + Date.now();

        downloadBtn.href = data.download;

        downloadBtn.hidden = false;

        message.textContent =
            "✦ ARI has created your AI artwork!";

    }

    catch (error) {

        message.textContent = error.message;

    }

    finally {

        transformBtn.disabled = false;

        transformBtn.textContent =
            "✦ TRANSFORM INTO CARTOON";

    }

});
