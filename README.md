# CSV & JSON Cleaner + Profiler

Paste CSV or JSON text, get back clean data plus a per-column quality
profile. This Actor does **not** scrape anything — it only processes
the data you paste into the input.

## What it does

- Trims leading/trailing whitespace from text values
- Removes fully empty rows
- Removes exact duplicate rows (keeps the first occurrence)
- Optionally normalizes headers (`Nama Lengkap` → `nama_lengkap`)
- Optionally drops columns that are empty in every row
- Optionally treats `NA`, `N/A`, `null`, `none`, `-` as empty values
- Auto-detects CSV delimiter (comma, semicolon, tab, pipe)
- Understands Indonesian number format (`1.500,50` → `1500.5`)

## Input

| Field | Description |
|---|---|
| `data` | CSV text with a header row, or JSON array of objects (max 2,000,000 characters) |
| `format` | `auto`, `csv`, or `json` |
| `delimiter` | `auto`, `,`, `;`, tab, or `\|` |
| `trimWhitespace` | Trim text values (default true) |
| `removeEmptyRows` | Drop fully empty rows (default true) |
| `removeDuplicates` | Drop exact duplicate rows (default true) |
| `normalizeHeaders` | Lowercase snake_case headers (default false) |
| `dropEmptyColumns` | Drop all-empty columns (default false) |
| `treatMarkersAsEmpty` | Treat NA/null/- as empty (default false) |
| `maxRows` | Safety cap on processed rows (default 10000) |

## Output

- **Dataset**: one item per cleaned row.
- **Key-value store `OUTPUT`**: summary (input/output rows, removed
  empty/duplicate counts, columns, warnings) and per-column profiles
  (inferred type, empty count/percent, unique values, and for numeric
  columns min/max/mean/median/sum).
- **Key-value store `cleaned.csv`**: the cleaned data as CSV text.

## Example

Input:

```csv
nama,kota,harga
Budi, Jakarta ,15000
Budi, Jakarta ,15000
Sari,Bandung,27500
,,
```

Output rows: Budi/Jakarta/15000 and Sari/Bandung/27500.
Summary reports 4 input rows, 2 output rows, 1 duplicate removed,
1 empty row removed. The `harga` profile reports integer type,
min 15000, max 27500, sum 42500.

## Pricing

Pay-per-event: one `cleaned-1000-rows` event per started 1,000
cleaned rows. See the Actor's pricing section in the Store for the
current price per event.

## Limits

- Input is pasted text, not a file upload or URL fetch.
- Nested JSON values are stringified, not flattened.
- Duplicate detection is exact-match after trimming, not fuzzy.
