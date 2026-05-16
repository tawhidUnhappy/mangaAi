import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import argparse

def add_watermark(input_folder):
    input_path = Path(input_folder)
    
    if not input_path.exists() or not input_path.is_dir():
        print("Invalid folder path.")
        return
    
    # Create new folder for watermarked images
    output_folder = input_path.parent / f"{input_path.name}_filename"
    output_folder.mkdir(exist_ok=True)
    
    # Try to load a common font, fallback if not found
    try:
        font = ImageFont.truetype("arial.ttf", 30)
    except:
        font = ImageFont.load_default()
    
    for img_file in input_path.iterdir():
        if img_file.suffix.lower() in [".png", ".jpg", ".jpeg", ".bmp", ".gif"]:
            with Image.open(img_file).convert("RGB") as im:
                # Determine text size
                draw = ImageDraw.Draw(im)
                text = img_file.name
                bbox = draw.textbbox((0,0), text, font=font)
                text_width = bbox[2] - bbox[0]
                text_height = bbox[3] - bbox[1]
                
                # Add extra space at the bottom for watermark
                padding = 10
                new_height = im.height + text_height + 2 * padding
                new_im = Image.new("RGB", (im.width, new_height), color=(0, 0, 0))
                
                # Paste the original image on top
                new_im.paste(im, (0, 0))
                
                # Draw watermark in the black area
                draw = ImageDraw.Draw(new_im)
                x = padding
                y = im.height + padding
                draw.text((x, y), text, font=font, fill=(255, 255, 255))
                
                # Save to new folder
                new_im.save(output_folder / img_file.name)
                print(f"Saved watermarked image: {img_file.name}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Watermark images with filenames.")
    parser.add_argument("folder", help="Path to the folder containing images")
    args = parser.parse_args()
    
    add_watermark(args.folder)
