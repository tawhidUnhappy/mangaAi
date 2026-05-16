import os
import cv2
import numpy as np
from ultralytics import YOLO
from pathlib import Path

# OCR (pytesseract)
import pytesseract
from pytesseract import Output

# ======================================================================
# --- CONFIGURATION ---
# ======================================================================
INPUT_FOLDER = "./tmp/cropped_panels"
MODELS_FOLDER = "./models"
BUBBLES_MODEL_NAME = "bubbles.pt"
PANELS_MODEL_NAME = "panels.pt"

VERTICAL_THRESHOLD_PX = 4642

# grouping
MIN_OVERLAP_PX = 10
VERTICAL_MERGE_GAP = (
    30  # if boxes are within this vertical gap, treat as overlapping for grouping
)

# model params
MODEL_INPUT_SIZE = (1280, 1280)
CONF_THRESHOLD = 0.25
IOU_THRESHOLD = 0.45

# OCR & padding
OCR_CONF_THRESHOLD = 50  # minimum OCR confidence to keep a word box (0-100)
PAD_PIXELS = (
    16  # pad each detected/merged box by this many pixels (helps include bubble tails)
)
MIN_CROP_WIDTH = 40  # ignore tiny crops narrower than this
# ======================================================================


def resize_with_padding(image, new_shape=(1280, 1280), color=(0, 0, 0)):
    shape = image.shape[:2]
    if isinstance(new_shape, int):
        new_shape = (new_shape, new_shape)

    r = min(new_shape[0] / shape[0], new_shape[1] / shape[1])
    ratio = (r, r)
    new_unpad = int(round(shape[1] * r)), int(round(shape[0] * r))
    dw, dh = new_shape[1] - new_unpad[0], new_shape[0] - new_unpad[1]
    dw /= 2
    dh /= 2

    if shape[::-1] != new_unpad:
        image = cv2.resize(image, new_unpad, interpolation=cv2.INTER_LINEAR)
    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    image = cv2.copyMakeBorder(
        image, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color
    )
    return image, ratio, (dw, dh)


def scale_boxes(img1_shape, boxes, img0_shape, ratio_pad=None):
    if ratio_pad is None:
        gain = min(img1_shape[0] / img0_shape[0], img1_shape[1] / img0_shape[1])
        pad = (img1_shape[1] - img0_shape[1] * gain) / 2, (
            img1_shape[0] - img0_shape[0] * gain
        ) / 2
    else:
        gain = ratio_pad[0][0]
        pad = ratio_pad[1]

    boxes[:, [0, 2]] -= pad[0]
    boxes[:, [1, 3]] -= pad[1]
    boxes[:, :4] /= gain
    clip_boxes(boxes, img0_shape)
    return boxes


def clip_boxes(boxes, shape):
    boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, shape[1])
    boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, shape[0])


def is_inside(box1, box2):
    return (
        box1[0] >= box2[0]
        and box1[1] >= box2[1]
        and box1[2] <= box2[2]
        and box1[3] <= box2[3]
    )


def get_overlap_pixels(box1, box2):
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])
    intersection_area = max(0, x2 - x1) * max(0, y2 - y1)
    return intersection_area


def vertical_gap(box1, box2):
    # returns the vertical gap (if any) between boxes (0 if overlapping)
    top = max(box1[1], box2[1])
    bottom = min(box1[3], box2[3])
    if bottom >= top:
        return 0
    return top - bottom


def group_boxes(boxes):
    if not boxes:
        return []

    groups = []
    boxes = sorted(boxes, key=lambda x: x[1])  # sort by y1

    for box in boxes:
        merged = False
        for group in groups:
            for member_box in group:
                if (
                    get_overlap_pixels(box, member_box) >= MIN_OVERLAP_PX
                    or is_inside(box, member_box)
                    or is_inside(member_box, box)
                    or vertical_gap(box, member_box) <= VERTICAL_MERGE_GAP
                ):
                    group.append(box)
                    merged = True
                    break
            if merged:
                break
        if not merged:
            groups.append([box])

    merged_boxes = []
    for group in groups:
        if not group:
            continue
        min_x = min(b[0] for b in group)
        min_y = min(b[1] for b in group)
        max_x = max(b[2] for b in group)
        max_y = max(b[3] for b in group)
        merged_boxes.append([min_x, min_y, max_x, max_y])
    return merged_boxes


def expand_box(box, pad, shape):
    x1, y1, x2, y2 = box
    x1 = max(0, int(x1 - pad))
    y1 = max(0, int(y1 - pad))
    x2 = min(shape[1], int(x2 + pad))
    y2 = min(shape[0], int(y2 + pad))
    return [x1, y1, x2, y2]


def get_ocr_boxes(image, conf_thr=OCR_CONF_THRESHOLD):
    """
    Use pytesseract to return word-level bounding boxes on the original image.
    Returns list of [x1, y1, x2, y2] in original image coordinates.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    # Optional preprocessing could go here (adaptiveThreshold, denoise), keep simple for now.
    data = pytesseract.image_to_data(gray, output_type=Output.DICT)
    boxes = []
    n_boxes = len(data["level"])
    for i in range(n_boxes):
        conf = data["conf"][i]
        try:
            conf_val = float(conf)
        except:
            continue
        if conf_val >= conf_thr:
            x, y, w, h = (
                data["left"][i],
                data["top"][i],
                data["width"][i],
                data["height"][i],
            )
            if w > 0 and h > 0:
                boxes.append([x, y, x + w, y + h])
    return boxes


def rename_files_sequentially(folder_path):
    print("\n--- Starting Final Renaming Process ---")
    image_extensions = (".png", ".jpg", ".jpeg")
    try:
        files = sorted(
            [f for f in os.listdir(folder_path) if f.lower().endswith(image_extensions)]
        )
    except FileNotFoundError:
        print(f"Error: Directory not found at {folder_path}")
        return

    if not files:
        print("No image files to rename.")
        return

    temp_suffix = ".tmp_rename"
    temp_files = []

    print("Step 1: Renaming to temporary filenames...")
    for old_name in files:
        old_path = os.path.join(folder_path, old_name)
        temp_path = old_path + temp_suffix
        try:
            os.rename(old_path, temp_path)
            temp_files.append(temp_path)
        except OSError as e:
            print(
                f"  -> ERROR: Could not rename {old_name}. Halting process. Error: {e}"
            )
            return

    print("Step 2: Renaming to final sequential filenames...")
    num_digits = max(3, len(str(len(temp_files))))

    for i, temp_path in enumerate(temp_files):
        original_ext = Path(temp_path.replace(temp_suffix, "")).suffix
        new_name = f"{i + 1:0{num_digits}d}{original_ext}"
        new_path = os.path.join(folder_path, new_name)
        try:
            os.rename(temp_path, new_path)
            print(f"  -> Renamed {Path(temp_path).name} to {new_name}")
        except OSError as e:
            print(
                f"  -> ERROR: Could not rename {Path(temp_path).name} to {new_name}. Error: {e}"
            )

    print("--- Renaming Process Complete ---")


def main():
    bubbles_model_path = os.path.join(MODELS_FOLDER, BUBBLES_MODEL_NAME)
    panels_model_path = os.path.join(MODELS_FOLDER, PANELS_MODEL_NAME)

    try:
        bubbles_model = YOLO(bubbles_model_path)
        panels_model = YOLO(panels_model_path)
    except Exception as e:
        print(f"Error loading models: {e}. Check paths in the configuration.")
        return

    image_files = sorted(
        [
            f
            for f in os.listdir(INPUT_FOLDER)
            if f.lower().endswith((".png", ".jpg", ".jpeg"))
        ]
    )

    for image_name in image_files:
        image_path = os.path.join(INPUT_FOLDER, image_name)
        original_image = cv2.imread(image_path)

        if original_image is None:
            print(f"Could not read image: {image_path}")
            continue

        original_height, original_width = original_image.shape[:2]

        if original_height > VERTICAL_THRESHOLD_PX:
            print(f"Processing {image_name} (H: {original_height}px)...")
            resized_image, ratio, pad = resize_with_padding(
                original_image, new_shape=MODEL_INPUT_SIZE
            )

            bubbles_results = bubbles_model(
                resized_image, conf=CONF_THRESHOLD, iou=IOU_THRESHOLD, verbose=False
            )
            panels_results = panels_model(
                resized_image, conf=CONF_THRESHOLD, iou=IOU_THRESHOLD, verbose=False
            )

            all_boxes = []
            for result in bubbles_results:
                if result.boxes is not None:
                    boxes = result.boxes.xyxy.cpu().numpy()
                    all_boxes.extend(
                        scale_boxes(
                            resized_image.shape[:2],
                            boxes,
                            original_image.shape,
                            (ratio, pad),
                        ).tolist()
                    )
            for result in panels_results:
                if result.boxes is not None:
                    boxes = result.boxes.xyxy.cpu().numpy()
                    all_boxes.extend(
                        scale_boxes(
                            resized_image.shape[:2],
                            boxes,
                            original_image.shape,
                            (ratio, pad),
                        ).tolist()
                    )

            # Add OCR boxes (word boxes) to preserve text
            try:
                ocr_boxes = get_ocr_boxes(original_image, conf_thr=OCR_CONF_THRESHOLD)
                if ocr_boxes:
                    all_boxes.extend(ocr_boxes)
            except Exception as e:
                print("  -> OCR failed:", e)

            if not all_boxes:
                print(f"  -> No objects detected in {image_name}.")
                continue

            # Expand each box a little to include tails and speech markers
            all_boxes = [
                expand_box(b, PAD_PIXELS, original_image.shape) for b in all_boxes
            ]

            grouped_boxes = group_boxes(all_boxes)
            print(f"  -> Detected {len(grouped_boxes)} groups. Cropping and saving...")

            stem = Path(image_name).stem
            saved_count = 0
            for i, box in enumerate(sorted(grouped_boxes, key=lambda b: b[1])):
                x1, y1, x2, y2 = map(int, box)

                # ignore very small crops
                if (x2 - x1) < MIN_CROP_WIDTH or (y2 - y1) < 10:
                    print(f"    - Skipping tiny crop {x1,y1,x2,y2}")
                    continue

                cropped_image = original_image[y1:y2, x1:x2]

                output_filename = f"{stem}_{i+1:02d}.jpg"
                output_path = os.path.join(INPUT_FOLDER, output_filename)
                cv2.imwrite(output_path, cropped_image)
                print(f"    - Saved {output_path}")
                saved_count += 1

            if saved_count > 0:
                try:
                    os.remove(image_path)
                    print(f"  -> Deleted original image: {image_name}")
                except OSError as e:
                    print(f"  -> ERROR deleting {image_name}: {e}")

    rename_files_sequentially(INPUT_FOLDER)


if __name__ == "__main__":
    # if tesseract binary not in PATH, set it here, e.g.:
    # pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    main()
