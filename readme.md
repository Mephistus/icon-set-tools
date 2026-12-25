# Icon Set Tools: Folder Icon Reroller

This script automatically updates Windows folder icons by picking an image from within each subfolder. It chooses randomly by default, and you can also prefer a specific filename in every folder. It frames detected faces by default and can frame buttocks with `--butts`. It converts the square crop to an `.ico` file and handles the `desktop.ini` configuration and file attributes automatically.

## Before
![Before](screenshots/ss1.jpg)
## After
![After](screenshots/ss2.jpg)

## How it Works
1. **Image selection** uses the requested file when it can be read. Otherwise, it checks the folder's `.jpg`, `.jpeg`, `.png`, and `.bmp` files in random order for a match. If the folder has no readable images, it searches its subfolders in random order and can descend several levels. It uses the first readable image it tried when the search finds no match.
2. **Image processing** uses YuNet to detect faces, including faces turned to the side, or NudeNet in buttocks mode. It centers a square crop on the largest detection for the selected subject and leaves some space around it. Face mode and `--butts` use a center crop when the detector finds no match. The crop is resized to 256×256.
3. **Configuration** writes the icon and `desktop.ini`, replacing any existing versions, and sets the Windows file attributes.
4. **Refresh** triggers a shell notification to update icons immediately.

## Requirements
* **Windows OS**
* **Python 3.x**
* **Pillow and OpenCV 4.10 or later in the 4.x series**

  ```sh
  python -m pip install Pillow "opencv-python-headless>=4.10,<5"
  ```

## Buttocks mode

Install the optional [NudeNet package](https://pypi.org/project/nudenet/3.4.2/), which includes the local detection model for clothed and exposed buttocks.

```powershell
python -m pip install "nudenet==3.4.2"
```

| Command | What it looks for |
| --- | --- |
| `python set_icons.py --butts-exposed --reroll` | Exposed buttocks |
| `python set_icons.py --butts-covered --reroll` | Clothed buttocks |
| `python set_icons.py --butts --reroll` | Either category, with a center crop as fallback |

The exposed and covered modes search nested folders when there is no local match and skip folders where the search finds none. In those modes, `--image` tries the named file first and still requires a match. Omit `--reroll` to preserve existing icons. These flags also work with `--deep`, `run.bat`, and `set-icons`.

## Run from any folder

Keep the script and model in this project and add its `bin` directory to your Windows user PATH. Open a new terminal and run `set-icons` from the folder containing your photo subfolders.

```powershell
set-icons --deep --reroll
```

Use `set-icons --root "D:\Photo Collection" --deep --reroll` to choose a collection from another directory.

## Run from the script folder

1. Place `set_icons.py` and `face_detection_yunet_2023mar.onnx` together in the root directory.
2. Run `run.bat` or `python set_icons.py`. The batch launcher accepts the same flags and keeps the window open after the command finishes.

By default, only immediate subfolders are processed, and existing icons are preserved.

* `python set_icons.py -d` (or `--deep`): process all nested subfolders at every depth.
* `python set_icons.py -r` (or `--reroll`): regenerate existing icons.
* `python set_icons.py -d -r`: regenerate icons throughout the folder tree.
* `run.bat --deep --reroll`: regenerate icons throughout the folder tree and keep the output visible.
* `python set_icons.py --image cover.jpg`: use `cover.jpg` in each folder when present, or search in random order for an image with a face.
* `python set_icons.py -d --image cover.jpg`: apply the same preference throughout the folder tree.

The `--image` value is matched against filenames within source folders, ignoring letter case. The subfolder search works in both modes. `--deep` also generates separate icons for the nested folders it visits. Both nested traversals skip symbolic links and directory junctions.

The bundled YuNet face detector runs locally and is distributed under the MIT license. [Model source](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) · [License](YuNet-LICENSE.txt)
