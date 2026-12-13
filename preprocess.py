#!/usr/bin/env python3
"""
Download and process Europarl-NL into embedded Dutch word frequency assets
(src/words.txt.gz and src/freqs.bin.gz) and optionally a frequency table.
Zero external dependencies (Python 3.10+ stdlib only).
"""

from __future__ import annotations

import argparse
import gzip
import io
import re
import struct
import sys
import tarfile
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Iterable

EUROPARL_URL = "https://www.statmt.org/europarl/v7/nl-en.tgz"

# Matches Dutch words including diacritics and internal hyphens (e.g., "zuid-holland", "één").
WORD_RE = re.compile(r"\b[A-Za-zÀ-ÖØ-öø-ÿ]+(?:-[A-Za-zÀ-ÖØ-öø-ÿ]+)*\b")

# Single-character Dutch words worth keeping when min-len == 2.
ALLOWED_SINGLE_CHAR = {"u"}


def download_if_missing(url: str, dest: Path) -> Path:
    """Download a file to cache if it does not already exist."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        print(f"[cache] Using {dest}", file=sys.stderr)
        return dest

    print(f"[download] Fetching {url} -> {dest}", file=sys.stderr)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "europarl-freq-builder/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
        downloaded = 0
        while chunk := resp.read(1024 * 256):
            out.write(chunk)
            downloaded += len(chunk)
            if downloaded % (20 * 1024 * 1024) < len(chunk):
                print(f"  ... {downloaded / (1024 * 1024):.1f} MB", file=sys.stderr)
    tmp.replace(dest)
    return dest


def load_word_set(path: Path) -> set[str]:
    """Load a one-entry-per-line word list as lowercase strings."""
    words: set[str] = set()
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            w = line.strip().lower()
            if w and not w.startswith("#"):
                words.add(w)
    return words


def iter_europarl_lines(archive_path: Path) -> Iterable[str]:
    """Stream lines from europarl-v7.nl-en.nl inside the .tgz archive."""
    with tarfile.open(archive_path, mode="r:gz") as tar:
        for member in tar:
            if member.isfile() and member.name.endswith(".nl"):
                raw = tar.extractfile(member)
                if raw is None:
                    raise RuntimeError(f"Could not extract {member.name}")
                with io.TextIOWrapper(raw, encoding="utf-8", errors="replace") as wrapper:
                    yield from wrapper
                return
        raise RuntimeError(f"No .nl file found inside {archive_path}")


def iter_plain_lines(paths: list[Path]) -> Iterable[str]:
    """Stream lines from one or more local UTF-8 text files."""
    for p in paths:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            yield from fh


def count_corpus(lines: Iterable[str]) -> tuple[Counter[str], int]:
    """Tokenize corpus lines and count lowercase word occurrences."""
    freq_total: Counter[str] = Counter()
    total_tokens = 0

    for line in lines:
        for match in WORD_RE.finditer(line):
            freq_total[match.group(0).lower()] += 1
            total_tokens += 1

    return freq_total, total_tokens


def write_deterministic_gzip(dest: Path, payload: bytes) -> None:
    """Write gzip bytes atomically with fixed metadata for reproducible builds."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with tmp.open("wb") as raw_fh:
        with gzip.GzipFile(
            filename="",
            mode="wb",
            compresslevel=9,
            mtime=0,
            fileobj=raw_fh,
        ) as gz_fh:
            gz_fh.write(payload)
    tmp.replace(dest)


def write_embedded_assets(out_dir: Path, kept: list[tuple[str, int]]) -> tuple[Path, Path]:
    """Write compressed words.txt.gz and freqs.bin.gz assets for the Rust binary."""
    words_bytes = "".join(f"{word}\n" for word, _ in kept).encode("utf-8")
    freqs_bytes = b"".join(struct.pack("<I", count) for _, count in kept)

    words_gz = out_dir / "words.txt.gz"
    freqs_gz = out_dir / "freqs.bin.gz"
    write_deterministic_gzip(words_gz, words_bytes)
    write_deterministic_gzip(freqs_gz, freqs_bytes)
    return words_gz, freqs_gz


def write_frequency_table(dest: Path, fmt: str, kept: list[tuple[str, int]]) -> None:
    """Write an optional TSV or CSV frequency table."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    sep = "\t" if fmt == "tsv" else ","
    with dest.open("w", encoding="utf-8", newline="\n") as out:
        out.write(f"word{sep}count\n")
        for word, count in kept:
            out.write(f"{word}{sep}{count}\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build Dutch word frequency assets from Europarl-NL."
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("src"),
        help="Output directory for words.txt.gz and freqs.bin.gz (default: src)",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path(".cache/europarl-freq"),
        help="Directory for cached downloads (default: .cache/europarl-freq)",
    )
    parser.add_argument(
        "--input",
        type=Path,
        nargs="*",
        help="Optional local UTF-8 text file(s) to process instead of downloading Europarl.",
    )
    parser.add_argument(
        "--min-freq",
        type=int,
        default=5,
        help="Minimum total occurrences to keep a word (default: 5, must be >= 1)",
    )
    parser.add_argument(
        "--min-len",
        type=int,
        default=2,
        help="Minimum word length (default: 2; 'u' is always allowed)",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=0,
        help="Optional cap on number of output words (0 = no cap)",
    )
    parser.add_argument(
        "--blocklist",
        type=Path,
        help="Optional path to a custom newline-separated blocklist",
    )
    parser.add_argument(
        "--export-table",
        type=Path,
        help="Optional path to also export a frequency table (tsv or csv)",
    )
    parser.add_argument(
        "--format",
        choices=("tsv", "csv"),
        default="tsv",
        help="Schema for --export-table: tsv or csv (default: tsv)",
    )
    args = parser.parse_args()

    if args.min_freq < 1:
        parser.error("--min-freq must be >= 1")
    if args.min_len < 1:
        parser.error("--min-len must be >= 1")
    if args.top_n < 0:
        parser.error("--top-n must be >= 0")

    blocklist: set[str] = set()
    if args.blocklist:
        blocklist = load_word_set(args.blocklist)
        print(f"[filter] Loaded {len(blocklist):,} custom blocklist entries", file=sys.stderr)

    # 1. Stream and count corpus
    if args.input:
        lines = iter_plain_lines(args.input)
    else:
        archive = download_if_missing(EUROPARL_URL, args.cache_dir / "nl-en.tgz")
        lines = iter_europarl_lines(archive)

    print("[count] Tokenizing corpus...", file=sys.stderr)
    freq_total, total_tokens = count_corpus(lines)
    print(
        f"[count] Processed {total_tokens:,} tokens ({len(freq_total):,} raw unique types)",
        file=sys.stderr,
    )

    # 2. Filter and sort by descending frequency
    kept: list[tuple[str, int]] = []
    for word, count in freq_total.items():
        if count < args.min_freq:
            continue
        if len(word) < args.min_len and word not in ALLOWED_SINGLE_CHAR:
            continue
        if word in blocklist:
            continue
        kept.append((word, count))

    kept.sort(key=lambda item: (-item[1], item[0]))
    if args.top_n > 0:
        kept = kept[: args.top_n]

    if not kept:
        raise RuntimeError("No words remained after filtering")
    for word, count in kept:
        if not (1 <= count <= 0xFFFFFFFF):
            raise ValueError(f"Frequency out of u32 range for {word!r}: {count}")

    kept_token_sum = sum(c for _, c in kept)

    # 3. Write embedded binary/text gzip assets
    words_gz, freqs_gz = write_embedded_assets(args.out_dir, kept)
    print(
        f"[done] Wrote {len(kept):,} words ({kept_token_sum:,} tokens) -> "
        f"{words_gz}, {freqs_gz}",
        file=sys.stderr,
    )

    if args.export_table:
        write_frequency_table(args.export_table, args.format, kept)
        print(f"[done] Exported table -> {args.export_table}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
