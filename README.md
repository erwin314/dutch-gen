# Dutch Random Text Generator

A lightweight, self-contained CLI application to generate pseudo-Dutch text that is statistically representative of real Dutch word frequencies, but does not make grammatical sense. Perfect for generating search engine indexing test datasets.

## Performance
- **Binary Size**: ~748 KB (fully self-contained, no external database files needed at runtime).
- **Generation Speed**: ~117 MB/s throughput (1 million words in ~0.05s).
- **Startup Latency**: ~6ms (includes process startup and decompressing the embedded database assets).


## Usage
```bash
./dutch-gen [options]

Options:
  -w, --words <exact|min-max>   Generate text with exact words or range of words (e.g., 500 or 100-500)
  -b, --bytes <exact|min-max>   Generate text with exact bytes or range of bytes (e.g., 1000 or 500-1500)
  -i, --infinite                Generate text infinitely (streaming mode)
  -s, --seed <u64>              Specify seed for reproducible output
  -p, --pdf                     Generate output in PDF format
  -o, --output <file>           Write output to a file instead of stdout
  -h, --help                    Print this help menu
```

### Examples
```bash
# Generate exactly 500 words
./dutch-gen -w 500

# Generate between 500 and 1500 bytes reproducibly
./dutch-gen -b 500-1500 -s 42

# Stream text infinitely, piping it to target utilities
./dutch-gen -i | head -n 100

# Generate 500 words as a formatted PDF file
./dutch-gen -w 500 -p -o output.pdf

# Generate 1000 bytes of text directly to a text file
./dutch-gen -b 1000 -o output.txt
```

## Regenerating the Word List

The embedded frequency assets (`src/words.txt.gz` and `src/freqs.bin.gz`) can be rebuilt with:

```bash
python3 preprocess.py
```

`preprocess.py` requires Python 3.10+ with zero external dependencies and caches the downloaded corpus archive in `.cache/europarl-freq/`. Run `python3 preprocess.py --help` to inspect options (`--min-freq`, `--min-len`, `--top-n`, `--blocklist`, `--export-table`, etc.).

## Data Citation & License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for full details.

### Word Frequency Data & Attribution

The embedded Dutch word frequency database (71,329 words) is built directly from the **Europarl v7** Dutch–English parallel corpus (`nl-en.tgz`), extracted from the proceedings of the **European Parliament** (1996–2011).

- **Europarl Corpus (Philipp Koehn / European Parliament proceedings)**
  - Source: [https://www.statmt.org/europarl/](https://www.statmt.org/europarl/)
  - Credit: Extracted from the proceedings of the **European Parliament** (no known copyright restrictions).
  - Citation:
    > **Koehn, P. (2005).** *Europarl: A Parallel Corpus for Statistical Machine Translation.* Proceedings of Machine Translation Summit X: Papers, 79–86. Phuket, Thailand. ([ACL Anthology](https://aclanthology.org/2005.mtsummit-papers.11/))
