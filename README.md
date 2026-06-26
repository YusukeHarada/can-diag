# can-diag

CAN バスログ解析・診断統合 CLI ツール。UDS/J1939 デコード、ISO-TP 再組立て、リアルタイム送受信、ログリプレイに対応。

## 特徴

| 機能 | 説明 |
|------|------|
| **オフラインログ解析** | candump / Vector ASC / BLF / CSV を読み込み、UDS/J1939 を自動デコード |
| **ISO-TP 再組立て** | FF/CF/FC フレームを自動検出・再組立て |
| **UDS デコード** | SID・DID・NRC を人間可読テキストで表示 |
| **J1939 デコード** | 29bit 拡張フレームから PGN / SA / DA を自動解析 |
| **統計** | バスロード・フレーム周期（mean/max/σ）・エラー数 |
| **HTML レポート** | 統計グラフとサマリー表を HTML ファイルに出力 |
| **リアルタイム受信** | 受信フレームをリアルタイムでデコード表示 |
| **ログ自動保存** | 受信ログを candump / ASC / JSON Lines で保存 |
| **フレーム送信** | 生フレーム / UDS(ISO-TP) / J1939 の送信 |
| **ログリプレイ** | ログファイルを時刻順に再生して送信 |
| **対話型送信** | メッセージ一覧から選択・周期送信 |
| **クロスプラットフォーム** | macOS / Windows / Linux 対応 |

---

## インストール

```bash
pip install can-diag
```

CAN ハードウェアを使う場合:

```bash
pip install "can-diag[pcan]"   # PEAK PCAN-USB
pip install "can-diag[kvaser]" # Kvaser
```

---

## クイックスタート（ハードウェア不要）

`examples/` にサンプルファイルが含まれています。仮想インターフェースを使えば CAN HW なしで動作確認できます。

```bash
# ログファイルを解析（UDS/J1939 デコード + 統計表示）
can-diag analyze examples/sample.asc

# リプレイ（サンプルログを仮想バスに送信）
can-diag replay examples/sample.asc --interface virtual

# 設定ファイルを使ったリアルタイム受信
cp examples/can-diag.yaml can-diag.yaml
can-diag live --config can-diag.yaml
```

---

## コマンドリファレンス

### `can-diag analyze` — オフラインログ解析

CANログファイルを読み込み、UDS/J1939 デコード・統計・レポートを出力します。

```
can-diag analyze [OPTIONS] INPUT_FILE
```

対応フォーマット: `.log`（candump）/ `.asc`（Vector ASC）/ `.blf`（BLF）/ `.csv`

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `--uds / --no-uds` | 有効 | UDS デコード |
| `--j1939 / --no-j1939` | 有効 | J1939 デコード |
| `--filter-id TEXT` | — | CAN ID フィルタ（hex、複数指定可） |
| `--filter-pgn TEXT` | — | J1939 PGN フィルタ（hex、複数指定可） |
| `--filter-direction [RX\|TX]` | — | 方向フィルタ |
| `--ts-start FLOAT` | — | 開始タイムスタンプ [s] |
| `--ts-end FLOAT` | — | 終了タイムスタンプ [s] |
| `--output-html PATH` | — | HTML 統計レポートの出力先 |
| `--output-csv PATH` | — | デコード済み CSV の出力先 |
| `--stats / --no-stats` | 有効 | 統計サマリー表示 |

**使用例:**

```bash
# 基本的な解析（UDS/J1939 デコード + 統計）
can-diag analyze trace.asc

# CAN ID フィルタ（複数指定可）
can-diag analyze trace.asc --filter-id 18DADAF9 --filter-id 18DAF9DA

# J1939 PGN フィルタ
can-diag analyze trace.log --filter-pgn FECA

# HTML レポートと CSV を同時出力
can-diag analyze trace.asc --output-html report.html --output-csv decoded.csv

# タイムスタンプ範囲を指定
can-diag analyze trace.log --ts-start 10.0 --ts-end 20.0
```

**出力例:**

```
can-diag v0.1.0  |  Input: trace.asc  |  Frames: 8  |  Duration: 0.200s
────────────────────────────────────────────────────────────────────────────
TIMESTAMP     DIR  CAN-ID      TYPE     DECODE
────────────────────────────────────────────────────────────────────────────
 0.000100     RX   18DADAF9    J1939    PGN=0xDADA  SA=0xF9  DA=0xDA
                               UDS      >> DiagnosticSessionControl REQ  session=0x01
 0.003500     TX   18DAF9DA    J1939    PGN=0xDADA  SA=0xDA  DA=0xF9
                               UDS      << DiagnosticSessionControl RSP [POS]
 0.050000     RX   18DADAF9    J1939    PGN=0xDADA  SA=0xF9  DA=0xDA
                               UDS      [ISO-TP FF] total=10
 0.050020     TX   18DAF9DA    J1939    [ISO-TP FC]
 0.050040     RX   18DADAF9    J1939    [ISO-TP CF] SN=1
                               UDS      >> ReadDataByIdentifier REQ  DID=0xF190
 0.072000     TX   18DAF9DA    J1939    UDS      << ReadDataByIdentifier RSP [POS]  DID=0xF190
 0.100000     RX   18FECA00    J1939    PGN=0xFECA  SA=0x00  DA=0xFF (broadcast)
 0.200000     RX   18FECA00    J1939    PGN=0xFECA  SA=0x00  DA=0xFF (broadcast)

[STATS] Frames: 8  |  Duration: 0.200s  |  Errors: 0
```

---

### `can-diag live` — リアルタイム受信

CAN バスに接続してフレームをリアルタイムで受信・デコード表示します。

```
can-diag live [OPTIONS]
```

| オプション | 説明 |
|-----------|------|
| `--config PATH` | 設定ファイル（YAML） |
| `--interface TEXT` | CAN インターフェース（`virtual` / `pcan` / `kvaser`） |
| `--channel TEXT` | チャンネル（例: `0`, `PCAN_USBBUS1`） |
| `--bitrate INTEGER` | ビットレート [bps] |
| `--uds / --no-uds` | UDS デコード表示 |
| `--j1939 / --no-j1939` | J1939 デコード表示 |
| `--filter-id TEXT` | CAN ID フィルタ（複数指定可） |
| `--filter-direction [RX\|TX]` | 方向フィルタ |
| `--log-file PATH` | ログ保存先（拡張子: `.log` / `.asc` / `.jsonl`） |

**使用例:**

```bash
# 設定ファイルを使ってリアルタイム受信
can-diag live --config can-diag.yaml

# オプションで直接指定
can-diag live --interface pcan --channel PCAN_USBBUS1 --bitrate 500000

# 受信ログをファイルに保存（candump 形式）
can-diag live --config can-diag.yaml --log-file trace.log

# 受信ログを Vector ASC 形式で保存
can-diag live --config can-diag.yaml --log-file trace.asc

# 受信ログを JSON Lines 形式で保存
can-diag live --config can-diag.yaml --log-file trace.jsonl

# RX フレームのみ表示しつつ ASC で保存
can-diag live --config can-diag.yaml --filter-direction RX --log-file rx_only.asc
```

Ctrl+C で停止します。`--log-file` を指定した場合、停止時にファイルを正常にクローズします（ASC 形式は `end of measurement` フッタを書き込みます）。

**ログ形式の特徴:**

| 拡張子 | 形式 | 特徴 |
|--------|------|------|
| `.log` | candump | テキスト。`can-diag replay` でそのまま再生可能 |
| `.asc` | Vector ASC | テキスト。CANalyzer/CANoe と互換 |
| `.jsonl` | JSON Lines | 構造化ログ。1行1フレームで JSON パース可能 |

---

### `can-diag replay` — ログリプレイ

CANログファイルをタイムスタンプ順に再生して CAN バスに送信します。

```
can-diag replay [OPTIONS] INPUT_FILE
```

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `--config PATH` | — | 設定ファイル（YAML） |
| `--interface TEXT` | — | CAN インターフェース |
| `--channel TEXT` | — | チャンネル |
| `--bitrate INTEGER` | — | ビットレート [bps] |
| `--speed FLOAT` | `1.0` | 再生速度倍率（`2.0` = 2倍速） |
| `--filter-id TEXT` | — | 送信する CAN ID フィルタ（複数指定可） |
| `--uds / --no-uds` | — | UDS デコード表示 |
| `--j1939 / --no-j1939` | — | J1939 デコード表示 |

**使用例:**

```bash
# 1倍速でリプレイ
can-diag replay examples/sample.asc --config can-diag.yaml

# 2倍速でリプレイ
can-diag replay trace.log --config can-diag.yaml --speed 2.0

# 特定 CAN ID のみ再生
can-diag replay trace.asc --config can-diag.yaml --filter-id 18DADAF9

# 実機接続でリプレイ
can-diag replay trace.log --interface pcan --channel PCAN_USBBUS1 --bitrate 500000
```

---

### `can-diag send raw` — 生フレーム送信

```
can-diag send raw [OPTIONS] DATA_HEX...
```

| オプション | 説明 |
|-----------|------|
| `--config PATH` | 設定ファイル（YAML） |
| `--interface TEXT` | CAN インターフェース |
| `--channel TEXT` | チャンネル |
| `--bitrate INTEGER` | ビットレート [bps] |
| `--id TEXT` | CAN ID（hex）**必須** |
| `--standard` | 11-bit 標準フレームとして送信（省略時は 29-bit 拡張） |

**使用例:**

```bash
# 29-bit 拡張フレームを送信
can-diag send raw --config can-diag.yaml --id 18DADAF9 02 3E 00

# 11-bit 標準フレームを送信
can-diag send raw --config can-diag.yaml --id 7DF 02 01 0D --standard
```

---

### `can-diag send uds` — UDS 送信

ISO-TP で UDS リクエストを送信し、応答を受信してデコード表示します。

```
can-diag send uds [OPTIONS] DATA_HEX...
```

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `--config PATH` | — | 設定ファイル（YAML） |
| `--interface TEXT` | — | CAN インターフェース |
| `--channel TEXT` | — | チャンネル |
| `--bitrate INTEGER` | — | ビットレート [bps] |
| `--id TEXT` | — | 送信先 CAN ID（hex）**必須** |
| `--timeout FLOAT` | `2.0` | 応答待ちタイムアウト [s] |

**使用例:**

```bash
# ReadDataByIdentifier DID=0xF190 (VIN)
can-diag send uds --config can-diag.yaml --id 18DADAF9 22 F1 90

# DiagnosticSessionControl (ExtendedDiagnosticSession)
can-diag send uds --config can-diag.yaml --id 18DADAF9 10 03

# タイムアウトを 5 秒に延長
can-diag send uds --config can-diag.yaml --id 18DADAF9 --timeout 5.0 22 F1 90
```

---

### `can-diag send j1939` — J1939 フレーム送信

PGN / SA / DA から CAN ID を自動計算して送信します。

```
can-diag send j1939 [OPTIONS] DATA_HEX...
```

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `--config PATH` | — | 設定ファイル（YAML） |
| `--interface TEXT` | — | CAN インターフェース |
| `--channel TEXT` | — | チャンネル |
| `--bitrate INTEGER` | — | ビットレート [bps] |
| `--pgn TEXT` | — | PGN（hex）**必須** |
| `--sa TEXT` | — | Source Address（hex）**必須** |
| `--da TEXT` | — | Destination Address（hex）**必須** |
| `--priority INTEGER` | `6` | 優先度（0–7） |

**使用例:**

```bash
# PGN=0xF004, SA=0xF9, DA=0xDA → CAN ID=0x18F004F9 で送信
can-diag send j1939 --config can-diag.yaml \
  --pgn F004 --sa F9 --da DA 22 F1 90

# ブロードキャスト（DA=FF）
can-diag send j1939 --config can-diag.yaml \
  --pgn FECA --sa 00 --da FF FE CA 00 00 00 00 00
```

**CAN ID の自動計算:**

```
Priority(3bit) | PGN(18bit) | SA(8bit) = 29bit 拡張フレーム

例: Priority=6, PGN=0xF004, SA=0xF9, DA=0xDA
  → CAN ID = 0x18F004F9
```

---

### `can-diag send list` — 対話型メッセージ送信

設定ファイルで定義したメッセージ一覧を表示し、番号選択で送信します。周期送信にも対応しています。

```
can-diag send list [OPTIONS]
```

| オプション | 説明 |
|-----------|------|
| `--config PATH` | 設定ファイル（YAML）**必須** |
| `--interface TEXT` | CAN インターフェース |
| `--channel TEXT` | チャンネル |
| `--bitrate INTEGER` | ビットレート [bps] |
| `--uds / --no-uds` | UDS デコード表示 |
| `--j1939 / --no-j1939` | J1939 デコード表示 |

**使用例:**

```bash
can-diag send list --config can-diag.yaml
```

**操作方法:**

```
No.  名前               CAN-ID      データ       周期
  1  TesterPresent      18DADAF9    02 3E 00       -
  2  ReadVIN            18DADAF9    03 22 F1 90    -
  3  EngineRPM_req      18FF0001    01 0C        100ms
選択 (s=再表示, q=終了) > 1
>> 送信: 18DADAF9  02 3E 00

選択 (s=再表示, q=終了) > 3
>> 周期送信開始: EngineRPM_req (100ms)

選択 (s=再表示, q=終了) > 3
>> 周期送信停止: EngineRPM_req
```

| 入力 | 動作 |
|------|------|
| 番号（例: `1`） | 単発送信 / 周期送信トグル（`interval_ms` 指定のもの） |
| `s` | メッセージ一覧を再表示 |
| `q` / Ctrl+C / EOF | 終了（周期送信も全停止） |

メッセージ定義は設定ファイルの `messages` セクションで行います（`examples/can-diag.yaml` 参照）。

---

## 設定ファイル（YAML）

`can-diag live` / `can-diag send` 系コマンドは YAML 設定ファイルに対応しています。

```yaml
# バス接続
interface: virtual   # virtual / pcan / kvaser
channel: 0
bitrate: 500000

# デコード設定
decode:
  uds: true
  j1939: true

# フィルタ（live コマンド用）
filters:
  direction: null    # null / RX / TX
  ids: []
  pgns: []

# 送信メッセージ定義（send list コマンド用）
messages:
  - name: TesterPresent
    can_id: 0x18DADAF9
    data: [0x02, 0x3E, 0x00]
    interval_ms: null      # null=単発, 数値=周期送信[ms]

  - name: EngineRPM_req
    can_id: 0x18FF0001
    data: [0x01, 0x0C]
    interval_ms: 100
```

詳細なコメント付きサンプルは `examples/can-diag.yaml` を参照してください。

CLI オプションは設定ファイルの値を常に上書きできます:

```bash
can-diag live --config can-diag.yaml --interface pcan --bitrate 250000
```

---

## ハードウェア接続

| ハードウェア | interface 値 | 追加手順 |
|------------|-------------|---------|
| PEAK PCAN-USB | `pcan` | PCANドライバ + `pip install "can-diag[pcan]"` |
| Kvaser | `kvaser` | Kvaserドライバ + `pip install "can-diag[kvaser]"` |
| 仮想バス（テスト用） | `virtual` | 追加手順なし |

---

## ライセンス

MIT
