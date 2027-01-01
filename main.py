"""Grader entrypoint: copy PREDICTED.json to /output, falling back locally."""
import os
import shutil


def main():
    root = os.environ.get("MAKEFUN_BOT_DIR", os.path.dirname(os.path.abspath(__file__)))
    source = os.path.join(root, "PREDICTED.json")
    requested = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    out_dir = requested
    try:
        os.makedirs(out_dir, exist_ok=True)
        destination = os.path.join(out_dir, "PREDICTED.json")
        shutil.copyfile(source, destination)
    except OSError:
        out_dir = os.path.join(root, "output")
        os.makedirs(out_dir, exist_ok=True)
        destination = os.path.join(out_dir, "PREDICTED.json")
        shutil.copyfile(source, destination)
    print(destination)
    return destination


if __name__ == "__main__":
    main()
