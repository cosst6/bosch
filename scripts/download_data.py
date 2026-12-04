"""Download the BPI Challenge 2019 slice used here (CC BY 4.0) and check it is intact.

Source: Qureshi, A. R. A. (2025). BPIC19 event logs: 3-way matching, invoice before goods receipt.
Zenodo, doi:10.5281/zenodo.17295283. 217,406 of the 251,734 cases of the original BPI Challenge 2019 log
(van Dongen, 2019, doi:10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1).
"""
import hashlib
import sys
from pathlib import Path
from urllib.request import urlretrieve

URL = ("https://zenodo.org/api/records/17295283/files/"
       "BPIC19_3way_IbeforeGR_standardPO_complete.xes/content")
MD5 = "34dda2700f1f488fc5dded67feed3eac"


def main(out="data/bpic19_3way_ibgr.xes"):
    p = Path(out)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        print("downloading 560 MB from Zenodo ...")
        urlretrieve(URL, p)
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != MD5:
        sys.exit(f"checksum mismatch: {h.hexdigest()} (delete {p} and retry)")
    print("ok:", p)


if __name__ == "__main__":
    main(*sys.argv[1:])
