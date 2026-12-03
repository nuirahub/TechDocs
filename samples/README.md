# Samples

Synthetic technical documents used for the demo and the benchmark: ten about one pump set, and a held-out set of five about another kind of equipment.

| File | Document | Notes |
|---|---|---|
| `pump_p200.pdf` | Centrifugal pump P-200 | 2 pages: performance, parts, standards, compatibility |
| `motor_m55.pdf` | Three-phase induction motor M-55 | drives P-200, approved with D7-075 |
| `drive_d7_scan.pdf` | Variable-frequency drive D7-075 | **scanned, image-only**: exercises OCR |
| `pump_p250.pdf` | Centrifugal pump P-250 | 2 pages; same seal kit, bearing set and standards as P-200 |
| `motor_m75.pdf` | Three-phase induction motor M-75 | drives P-250, approved with D7-110; same terminal box as M-55 |
| `drive_d7_110.pdf` | Variable-frequency drive D7-110 | for M-75; takes the PT-10 sensor |
| `seal_kit_sk40_scan.pdf` | Spare parts: seal kit SK-40 | **scanned**; fits P-200 and P-250 |
| `bulletin_sb017.pdf` | Service bulletin SB-017 | replaces SK-40 with SK-40B and lowers the P-200 max. fluid temperature to 80 °C: **contradicts** `pump_p200.pdf` (90 °C) on purpose |
| `sensor_pt10.pdf` | Pressure transmitter PT-10 | another publisher; works with both drives |
| `pump_set_ps1_manual.pdf` | Installation manual, pump set PS-1 | 3 pages; names pump, motor, drive and sensor together |

The documents reference each other (pump → motor → drive, seal kit → pumps, manual → all of them), so questions and the graph can span files.

## Held-out set

[`heldout/`](heldout/) describes a compressed air station. Its wording differs on purpose ("must be operated with", "designed for", "supersedes", "for use on"), so a prompt cannot match phrases it was written against. The set was generated and committed before any prompt saw it and is used only to measure: prompts are never tuned on it.

| File | Document | Notes |
|---|---|---|
| `compressor_c30.pdf` | Screw compressor C-30 | must be operated with dryer DR-12; supersedes C-28 |
| `dryer_dr12.pdf` | Refrigeration dryer DR-12 | designed for C-30; complies with ISO 8573-1 |
| `service_kit_fk30_scan.pdf` | Service kit FK-30 | **scanned, image-only**; intake filter element and oil filter, for use on C-30 |
| `service_note_sn04.pdf` | Service note SN-04 | replaces oil separator OS-22 with OS-22B and lowers the C-30 max. pressure to 9 bar: **contradicts** `compressor_c30.pdf` (10 bar) on purpose |
| `air_station_as1_manual.pdf` | Installation manual, compressed air station AS-1 | 2 pages; names the compressor, dryer and pressure switch, and the spare service kit |

## Regenerating

Regenerate both sets, together with `eval/ground_truth.jsonl` and `eval/ground_truth_heldout.jsonl`:

```bash
python scripts/make_samples.py
```

All products, companies and values are fictional. The documents contain no real product
data and no data from any employer or customer.
