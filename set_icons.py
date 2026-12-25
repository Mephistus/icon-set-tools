import os
import random
import argparse
import ctypes
import stat
from functools import partial

import cv2
import numpy as np
from PIL import Image, ImageOps

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
FACE_MODEL_FILENAME = "face_detection_yunet_2023mar.onnx"


def is_linked_directory(path):
    try:
        info = os.lstat(path)
    except OSError:
        return True
    return (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT
    )


def walk_folders(root, shuffle=False):
    for current_root, folders, filenames in os.walk(root, followlinks=False):
        # Prune linked directories before descending, including Windows junctions.
        folders[:] = [
            folder for folder in folders
            if not is_linked_directory(os.path.join(current_root, folder))
        ]
        if shuffle:
            random.shuffle(folders)
        yield current_root, folders, filenames


def iter_folders(root, deep=False):
    if deep:
        for current_root, folders, _ in walk_folders(root):
            for folder in folders:
                yield os.path.join(current_root, folder)
    else:
        for folder in os.listdir(root):
            full_path = os.path.join(root, folder)
            if os.path.isdir(full_path):
                yield full_path

def find_largest_face(image):
    sample = image.convert("RGB")
    # Keep small faces visible on the first pass. Retry at a lower resolution for close-ups.
    for limit in (960, 320):
        sample.thumbnail((limit, limit), Image.Resampling.LANCZOS)
        FACE_DETECTOR.setInputSize(sample.size)
        bgr = cv2.cvtColor(np.asarray(sample), cv2.COLOR_RGB2BGR)
        _, faces = FACE_DETECTOR.detect(bgr)
        if faces is not None and len(faces) > 0:
            x, y, face_width, face_height = max(faces, key=lambda face: face[2] * face[3])[:4]
            scale_x, scale_y = image.width / sample.width, image.height / sample.height
            return x * scale_x, y * scale_y, face_width * scale_x, face_height * scale_y
        if max(sample.size) <= 320:
            break
    return None


def find_largest_buttocks(detector, classes, image):
    rgba = np.asarray(image.convert("RGBA"))
    boxes = (
        detection["box"] for detection in detector.detect(rgba)
        if detection["class"] in classes
    )
    return max(
        (box for box in boxes if box[2] > 0 and box[3] > 0),
        key=lambda box: box[2] * box[3],
        default=None,
    )


def crop_for_icon(image, box):
    width, height = image.size
    side = min(width, height)
    center_x, center_y = width / 2, height / 2
    if box is not None:
        x, y, subject_width, subject_height = box
        center_x = x + subject_width / 2
        center_y = y + subject_height / 2
        side = min(side, round(1.8 * max(subject_width, subject_height)))

    left = max(0, min(round(center_x - side / 2), width - side))
    top = max(0, min(round(center_y - side / 2), height - side))
    return image.crop((left, top, left + side, top + side))


def select_icon_from_images(
    folder_path, filenames, image_name, detect_subject=find_largest_face, allow_fallback=True,
):
    """Return a crop and whether it matched the filename or contained the subject."""
    valid_extensions = ('.jpg', '.jpeg', '.png', '.bmp')
    images = [name for name in filenames if name.lower().endswith(valid_extensions)]

    preferred_image = next(
        (name for name in images if image_name and name.casefold() == image_name.casefold()),
        None,
    )
    random.shuffle(images)
    if preferred_image is not None:
        images.remove(preferred_image)
        images.insert(0, preferred_image)

    icon = None
    for filename in images:
        try:
            with Image.open(os.path.join(folder_path, filename)) as source:
                image = ImageOps.exif_transpose(source)
                box = detect_subject(image)
                matched = box is not None or (allow_fallback and filename == preferred_image)
                if matched or (allow_fallback and icon is None):
                    icon = crop_for_icon(image, box).resize((256, 256), Image.Resampling.LANCZOS)
        except OSError:
            continue
        if matched:
            return icon, True
    return icon, False


def find_icon(folder_path, image_name, detect_subject=find_largest_face, allow_fallback=True):
    icon, _ = select_icon_from_images(
        folder_path, os.listdir(folder_path), image_name, detect_subject, allow_fallback,
    )
    if icon is not None or is_linked_directory(folder_path):
        return icon

    fallback = None
    for subfolder, _, filenames in walk_folders(folder_path, shuffle=True):
        if subfolder == folder_path:
            continue
        icon, matched = select_icon_from_images(
            subfolder, filenames, image_name, detect_subject, allow_fallback,
        )
        if matched:
            return icon
        if fallback is None:
            fallback = icon
    return fallback


def set_folder_icon(
    folder_path, reroll=False, image_name=None, detect_subject=find_largest_face, allow_fallback=True,
):
    icon_path = os.path.join(folder_path, "folder_icon.ico")

    # By default, preserve thumbnails that were already generated.
    if not reroll and os.path.isfile(icon_path):
        return False

    icon = find_icon(folder_path, image_name, detect_subject, allow_fallback)
    if icon is None:
        return False

    # Replace the existing icon only after preparing the new one.
    for extra_file in ["folder_icon.ico", "desktop.ini"]:
        path = os.path.join(folder_path, extra_file)
        if os.path.exists(path):
            ctypes.windll.kernel32.SetFileAttributesW(path, 0x80) # Reset to Normal
            os.remove(path)

    icon.save(icon_path, format="ICO", sizes=[(256, 256)])

    # Create desktop.ini.
    ini_path = os.path.join(folder_path, "desktop.ini")
    ini_content = [
        '[.ShellClassInfo]',
        'IconResource=folder_icon.ico,0',
        '[ViewState]',
        'Mode=',
        'Vid=',
        'FolderType=Generic'
    ]
    
    with open(ini_path, 'w') as f:
        f.write('\n'.join(ini_content))

    # Set Windows file and folder attributes.
    ctypes.windll.kernel32.SetFileAttributesW(icon_path, 0x02 | 0x04) # Hidden + System
    ctypes.windll.kernel32.SetFileAttributesW(ini_path, 0x02 | 0x04)  # Hidden + System
    ctypes.windll.kernel32.SetFileAttributesW(folder_path, 0x01)      # Read-Only flag
    return True

# --- EXECUTION ---
parser = argparse.ArgumentParser(description="Generate icons for folders with images.")
parser.add_argument(
    "--root",
    metavar="DIRECTORY",
    default=SCRIPT_DIR,
    help="process subfolders of this directory (default: the script's folder)",
)
parser.add_argument(
    "-d",
    "--deep",
    action="store_true",
    help="process all nested subfolders recursively",
)
parser.add_argument(
    "-r",
    "--reroll",
    action="store_true",
    help="regenerate thumbnails even when a folder already has one",
)
parser.add_argument(
    "--image",
    metavar="FILENAME",
    help="prefer this filename in each folder; search in random order for the subject if it is missing",
)
butts_mode = parser.add_mutually_exclusive_group()
butts_mode.add_argument(
    "--butts",
    dest="buttocks_classes",
    action="store_const",
    const=("BUTTOCKS_EXPOSED", "BUTTOCKS_COVERED"),
    help="frame exposed or covered buttocks (requires NudeNet)",
)
butts_mode.add_argument(
    "--butts-exposed",
    dest="buttocks_classes",
    action="store_const",
    const=("BUTTOCKS_EXPOSED",),
    help="frame exposed buttocks and skip folders without a match (requires NudeNet)",
)
butts_mode.add_argument(
    "--butts-covered",
    dest="buttocks_classes",
    action="store_const",
    const=("BUTTOCKS_COVERED",),
    help="frame covered buttocks and skip folders without a match (requires NudeNet)",
)
args = parser.parse_args()
root = os.path.abspath(args.root)
if not os.path.isdir(root):
    parser.error(f"Folder does not exist: {root}")

allow_fallback = args.buttocks_classes is None or len(args.buttocks_classes) > 1
if args.buttocks_classes is not None:
    try:
        from nudenet import NudeDetector
    except ModuleNotFoundError as error:
        if error.name != "nudenet":
            raise
        parser.exit(1, 'Buttocks detection requires NudeNet. Run: python -m pip install "nudenet==3.4.2"\n')
    detect_subject = partial(find_largest_buttocks, NudeDetector(), args.buttocks_classes)
else:
    try:
        with open(os.path.join(SCRIPT_DIR, FACE_MODEL_FILENAME), "rb") as model_file:
            face_model = np.frombuffer(model_file.read(), dtype=np.uint8)
    except FileNotFoundError:
        parser.exit(1, f"Place {FACE_MODEL_FILENAME} next to set_icons.py and try again.\n")

    FACE_DETECTOR = cv2.FaceDetectorYN.create("onnx", face_model, b"", (320, 320), 0.75)
    detect_subject = find_largest_face

print(f"Working in: {root}")
print("Mode: reroll existing thumbnails" if args.reroll else "Mode: preserve existing thumbnails")
print("Scope: all nested subfolders" if args.deep else "Scope: immediate subfolders")
skip_reason = "no readable images" if allow_fallback else "no matching images"

for full_path in iter_folders(root, deep=args.deep):
    folder = os.path.relpath(full_path, root)
    try:
        generated = set_folder_icon(
            full_path,
            reroll=args.reroll,
            image_name=args.image,
            detect_subject=detect_subject,
            allow_fallback=allow_fallback,
        )
        if generated:
            action = "Rerolled" if args.reroll else "Created"
            print(f"{action} icon for: {folder}")
        else:
            print(f"Skipped (thumbnail already exists or {skip_reason}): {folder}")
    except Exception as e:
        print(f"Failed {folder}: {e}")

# Final step: Force Windows to refresh the icons
ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
print("Finished! If icons don't update, press F5 in the folder.")
