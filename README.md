# can-diag

CAN bus log analyzer and diagnostic tool with UDS/J1939 decoding.

## Features

- **Log analysis (offline)**: candump / Vector ASC / BLF / CSV
- **ISO-TP reassembly**: Automatic FF/CF/FC frame reconstruction
- **UDS decoding**: SID, DID, NRC human-readable output
- **J1939 decoding**: PGN, SA, DA from 29-bit CAN ID
- **Statistics**: Bus load, frame period (mean/max/σ), error count
- **HTML report**: Visual dashboard output
- **macOS / Windows / Linux**: Works with virtual interface (no hardware needed for analysis)

## Installation

```bash
pip install can-diag
```

For hardware support:
```bash
pip install "can-diag[pcan]"   # PEAK PCAN-USB
pip install "can-diag[kvaser]" # Kvaser
```

## Usage

```bash
# Analyze a log file
can-diag analyze trace.asc --uds --j1939

# With HTML report output
can-diag analyze trace.log --output-html report.html

# Filter by CAN ID or J1939 PGN
can-diag analyze trace.asc --filter-id 18DADAF9
can-diag analyze trace.asc --filter-pgn FECA
```

## License

MIT
