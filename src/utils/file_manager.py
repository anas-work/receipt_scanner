from pathlib import Path


SUPPORTED_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".pdf"
}


def get_input_files(input_dir):
    files = []

    for file in Path(input_dir).rglob("*"):
        if file.suffix.lower() in SUPPORTED_EXTENSIONS:
            files.append(file)

    return sorted(files)