"""Download the Loghub log files into data/bronze/ (the Bronze layer).

Run from the project folder:  python3 pipelines/fetch_loghub.py
"""
import hashlib
import tarfile
import urllib.request
import zipfile
from pathlib import Path

BRONZE = Path("data/bronze")     # where the raw files go
SAMPLE = Path("data/sample")     # where the small samples go
SAMPLE_LINES = 2000              # how many lines to keep in each sample

# For each dataset: the download link and its official fingerprint (MD5)
DATASETS = {
    "HDFS_v1": ("https://zenodo.org/records/8196385/files/HDFS_v1.zip?download=1",
                "76a24b4d9a6164d543fb275f89773260"),
    "SSH": ("https://zenodo.org/records/8196385/files/SSH.tar.gz?download=1",
            "a44e40b4348697dabf2bba56885e0a38"),
}


# JOB 1: download
def download_file(url, target):
    if target.exists():
        print(f"  already downloaded, skipping: {target}")
        return
    print(f"  downloading {target.name} ... (may take a few minutes)")
    urllib.request.urlretrieve(url, target)
    
    
# JOB 2: check the file is complete, using its fingerprint
def check_file(path, expected_md5):
    digest = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)      # read 1 MB at a time
            if not chunk:
                break
            digest.update(chunk)
    if digest.hexdigest() != expected_md5:
        raise SystemExit(f"  {path} is damaged or incomplete: delete it and run again")
    print("  check OK: file is complete")
    
    
# JOB 3: unpack (unzip) the file
def unpack_file(archive, folder):
    if folder.exists():
        print(f"  already unpacked, skipping: {folder}")
        return
    folder.mkdir(parents=True)
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            z.extractall(folder)
    else:
        with tarfile.open(archive) as t:
            t.extractall(folder, filter="data")
    print(f"  unpacked into {folder}")
    
    
# JOB 4: copy the first 2,000 lines of each log into a small sample file
def write_sample(folder):
    SAMPLE.mkdir(parents=True, exist_ok=True)
    for log_file in folder.rglob("*.log"):
        sample_file = SAMPLE / f"{log_file.stem}_sample.log"
        with (
            open(log_file, encoding="utf-8", errors="replace") as source,
            open(sample_file, "w", encoding="utf-8") as sample,
        ):
            for line_number, line in enumerate(source):
                if line_number == SAMPLE_LINES:
                    break
                sample.write(line)
        print(f"  sample saved: {sample_file}")
        
        
# Run the four jobs for each dataset
def main():
    BRONZE.mkdir(parents=True, exist_ok=True)
    for name, (url, expected_md5) in DATASETS.items():
        print(f"{name}:")
        archive = BRONZE / url.split("/")[-1].split("?")[0]   # e.g. data/bronze/SSH.tar.gz
        download_file(url, archive)
        check_file(archive, expected_md5)
        unpack_file(archive, BRONZE / name)
        write_sample(BRONZE / name)
    print("Done.")


if __name__ == "__main__":
    main()