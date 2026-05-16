import os


def dump_py_and_txt_files(output_file="output_files_dump.txt"):
    current_dir = os.getcwd()
    skip_files = {output_file, "scans.py" , "crop.py"}

    with open(output_file, "w", encoding="utf-8") as out:
        for filename in os.listdir(current_dir):
            if filename in skip_files:
                continue
            if filename.endswith(".py") or filename.endswith(".txt"):
                file_path = os.path.join(current_dir, filename)
                if os.path.isfile(file_path):
                    out.write(f"{filename}:\n")
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                        out.write(f.read())
                    out.write("\n\n")  # Space between files


# Run it
dump_py_and_txt_files()
