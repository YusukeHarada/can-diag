# vehicle-diag

CAN バスログ解析・診断統合ツール。UDS/J1939 デコード、ISO-TP 再組立て、リアルタイム送受信、ログリプレイ、GUI に対応。

> 旧名称は `can-diag` です。コマンド名・パッケージ名（`vehicle_diag`）とも変更しました。設定ファイルの形式は変わらないため、既存の YAML は `--config` でそのまま使えます。

---

## 目次

- [特徴](#特徴)
- [インストール](#インストール)
- [クイックスタート](#クイックスタート（ハードウェア不要）)
- [GUI](#gui--vehicle-diag-gui)
- [コマンドリファレンス](#コマンドリファレンス)
  - [analyze — オフラインログ解析](#vehicle-diag-analyze--オフラインログ解析)
  - [live — リアルタイム受信](#vehicle-diag-live--リアルタイム受信)
  - [replay — ログリプレイ](#vehicle-diag-replay--ログリプレイ)
  - [send raw — 生フレーム送信](#vehicle-diag-send-raw--生フレーム送信)
  - [send uds — UDS 送信](#vehicle-diag-send-uds--uds-送信)
  - [send j1939 — J1939 フレーム送信](#vehicle-diag-send-j1939--j1939-フレーム送信)
  - [send list — 対話型送信](#vehicle-diag-send-list--対話型メッセージ送信)
- [設定ファイル](#設定ファイル-yaml)
- [ハードウェア接続](#ハードウェア接続)
- [CAN ログの保存](#can-ログの保存)
- [ライセンス](#ライセンス)

---

## 特徴

| 機能 | 説明 |
|------|------|
| **オフラインログ解析** | candump / Vector ASC / BLF / CSV を読み込み、UDS/J1939 を自動デコード |
| **ISO-TP 再組立て** | FF/CF/FC フレームを自動検出・再組立て |
| **UDS デコード** | SID・DID・NRC を人間可読テキストで表示 |
| **J1939 デコード** | 29-bit 拡張フレームから PGN / SA / DA を自動解析 |
| **統計・HTML レポート** | バスロード・フレーム周期・エラー数を集計し HTML ファイルに出力 |
| **リアルタイム受信** | 受信フレームをリアルタイムでデコード表示。ログ自動保存対応 |
| **フレーム送信** | 生フレーム / UDS(ISO-TP) / J1939 の送信 |
| **ログリプレイ** | ログファイルを時刻順に再生して送信 |
| **対話型送信** | メッセージ一覧から選択・周期送信 |
| **GUI** | PySide6 製のデスクトップ GUI（オプション） |
| **CLI / CI 対応** | GUI なしでも全 CLI 機能を利用可能。CI パイプラインでそのまま使用可 |
| **クロスプラットフォーム** | macOS / Windows / Linux 対応 |

---

## インストール

```bash
# CLI のみ（CI 環境・サーバー等）
pip install vehicle-diag

# GUI も使う場合
pip install "vehicle-diag[gui]"

# CAN ハードウェアを使う場合（CLI・GUI 共通）
pip install "vehicle-diag[pcan]"    # PEAK PCAN-USB
pip install "vehicle-diag[kvaser]"  # Kvaser

# 組み合わせインストール
pip install "vehicle-diag[gui,pcan]"
```

> **CLI と GUI は独立しています。** `pip install vehicle-diag`（GUI なし）でも全コマンドは動作します。
> CI パイプラインでは `pip install vehicle-diag` だけで十分です。

---

## クイックスタート（ハードウェア不要）

`examples/` にサンプルファイルが付属しています。仮想インターフェース（`virtual`）を使えば CAN HW なしで全機能を試せます。

```bash
# 1. サンプルログを解析（UDS/J1939 デコード + 統計表示）
vehicle-diag analyze examples/sample.asc

# 2. サンプルログをリプレイ（仮想バスに送信）
vehicle-diag replay examples/sample.asc --interface virtual

# 3. 設定ファイルをコピーしてリアルタイム受信
cp examples/vehicle-diag.yaml vehicle-diag.yaml
vehicle-diag live --config vehicle-diag.yaml

# 4. GUI を起動（pip install "vehicle-diag[gui]" が必要）
vehicle-diag gui
```

---

## GUI — `vehicle-diag gui`

```bash
pip install "vehicle-diag[gui]"
vehicle-diag gui
```

### 画面構成

```
┌─────────────────────────────────────────────────────────────────────┐
│ interface: [virtual ▾]  channel: [0]  bitrate: [500000 bps]         │
│                                      [▶ 開始]  [■ 停止]             │
├──────────────────────────────────────────────────────────────────────┤
│  [Trace]  [統計]  [送信]  [ログ解析]                                 │
├──────────────────────────────────────────────────────────────────────┤
│ (選択したタブのコンテンツ)                                            │
└──────────────────────────────────────────────────────────────────────┘
```

### タブ機能

| タブ | 機能 |
|-----|------|
| **Trace** | リアルタイム受信フレームの一覧表示。CAN-ID フィルタ・UDS/J1939 デコード・自動スクロール |
| **統計** | 受信フレーム数（合計/RX/TX/エラー）・バスロードメーター（直近 1 秒） |
| **送信** | Raw / UDS(ISO-TP) / J1939 フレームの送信フォーム。応答ログ表示 |
| **ログ解析** | ファイル選択 → オフライン解析 → 統計サマリー＋デコード結果テーブル表示 |

### 操作手順

1. ツールバーで `interface` / `channel` / `bitrate` を設定
2. **▶ 開始** をクリックして CAN バスに接続
3. Trace タブでフレームをリアルタイム確認
4. **■ 停止** で切断

> ログ解析タブは接続不要。ファイルを選んで「解析開始」だけで使えます。

---

## コマンドリファレンス

### `vehicle-diag analyze` — オフラインログ解析

CANログファイルを読み込み、UDS/J1939 デコード・統計・レポートを出力します。

```
vehicle-diag analyze [OPTIONS] INPUT_FILE
```

**対応フォーマット:** `.log`（candump）/ `.asc`（Vector ASC）/ `.blf`（BLF）/ `.csv`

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
vehicle-diag analyze trace.asc

# CAN ID フィルタ（複数指定可）
vehicle-diag analyze trace.asc --filter-id 18DADAF9 --filter-id 18DAF9DA

# J1939 PGN フィルタ
vehicle-diag analyze trace.log --filter-pgn FECA

# HTML レポートと CSV を同時出力
vehicle-diag analyze trace.asc --output-html report.html --output-csv decoded.csv

# タイムスタンプ範囲を指定して抽出
vehicle-diag analyze trace.log --ts-start 10.0 --ts-end 20.0

# UDS のみデコード（J1939 デコードを無効化）
vehicle-diag analyze trace.asc --no-j1939

# CI パイプラインでの利用例（終了コードでエラー検出）
vehicle-diag analyze trace.log --no-stats --output-csv result.csv
```

**出力例:**

```
vehicle-diag v0.1.0  |  Input: sample.asc  |  Frames: 8  |  Duration: 0.200s
────────────────────────────────────────────────────────────────────────────
TIMESTAMP     DIR  CAN-ID      DECODE
────────────────────────────────────────────────────────────────────────────
 0.000100     RX   18DADAF9    J1939: PGN=0xDADA SA=0xF9 DA=0xDA
                               UDS >> DiagnosticSessionControl REQ session=0x01
 0.003500     TX   18DAF9DA    J1939: PGN=0xDADA SA=0xDA DA=0xF9
                               UDS << DiagnosticSessionControl RSP [POS]
 0.050000     RX   18DADAF9    [ISO-TP FF] total=10
 0.050020     TX   18DAF9DA    [ISO-TP FC]
 0.050040     RX   18DADAF9    [ISO-TP CF] SN=1
                               UDS >> ReadDataByIdentifier REQ DID=0xF190
 0.072000     TX   18DAF9DA    UDS << ReadDataByIdentifier RSP [POS] DID=0xF190
 0.100000     RX   18FECA00    J1939: PGN=0xFECA SA=0x00 DA=0xFF (broadcast)
 0.200000     RX   18FECA00    J1939: PGN=0xFECA SA=0x00 DA=0xFF (broadcast)

[STATS] Busload: 0.1% avg  |  Max: 0.3%  |  Errors: 0  |  Frames: 8
```

---

### `vehicle-diag live` — リアルタイム受信

CAN バスに接続してフレームをリアルタイムで受信・デコード表示します。

```
vehicle-diag live [OPTIONS]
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

Ctrl+C で停止します。

**使用例:**

```bash
# 設定ファイルを使ってリアルタイム受信
vehicle-diag live --config vehicle-diag.yaml

# オプションで直接指定（設定ファイル不要）
vehicle-diag live --interface pcan --channel PCAN_USBBUS1 --bitrate 500000

# 受信しながらファイルに保存（candump 形式）
vehicle-diag live --config vehicle-diag.yaml --log-file trace.log

# 受信しながら Vector ASC 形式で保存
vehicle-diag live --config vehicle-diag.yaml --log-file trace.asc

# 受信しながら JSON Lines 形式で保存
vehicle-diag live --config vehicle-diag.yaml --log-file trace.jsonl

# RX フレームのみ表示しつつ ASC で保存
vehicle-diag live --config vehicle-diag.yaml --filter-direction RX --log-file rx_only.asc
```

**ログ保存形式:**

| 拡張子 | 形式 | 特徴 |
|--------|------|------|
| `.log` | candump | テキスト。`vehicle-diag replay` でそのまま再生可能 |
| `.asc` | Vector ASC | テキスト。CANalyzer / CANoe と互換 |
| `.jsonl` | JSON Lines | 構造化ログ。1行1フレームで JSON パース可能 |

---

### `vehicle-diag replay` — ログリプレイ

CANログファイルをタイムスタンプ順に再生して CAN バスに送信します。

```
vehicle-diag replay [OPTIONS] INPUT_FILE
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
# 1倍速でリプレイ（仮想バス）
vehicle-diag replay examples/sample.asc --config vehicle-diag.yaml

# 2倍速でリプレイ
vehicle-diag replay trace.log --config vehicle-diag.yaml --speed 2.0

# 特定 CAN ID のみ再生
vehicle-diag replay trace.asc --config vehicle-diag.yaml --filter-id 18DADAF9

# 実機接続でリプレイ
vehicle-diag replay trace.log --interface pcan --channel PCAN_USBBUS1 --bitrate 500000
```

---

### `vehicle-diag send raw` — 生フレーム送信

```
vehicle-diag send raw [OPTIONS] DATA_HEX...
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
vehicle-diag send raw --config vehicle-diag.yaml --id 18DADAF9 02 3E 00

# 11-bit 標準フレームを送信
vehicle-diag send raw --config vehicle-diag.yaml --id 7DF 02 01 0D --standard
```

---

### `vehicle-diag send uds` — UDS 送信

ISO-TP で UDS リクエストを送信し、応答を受信してデコード表示します。

```
vehicle-diag send uds [OPTIONS] DATA_HEX...
```

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `--config PATH` | — | 設定ファイル（YAML） |
| `--interface TEXT` | — | CAN インターフェース |
| `--channel TEXT` | — | チャンネル |
| `--bitrate INTEGER` | — | ビットレート [bps] |
| `--id TEXT` | — | 送信先 CAN ID（hex）**必須** |
| `--response-id TEXT` | 自動 | 応答の CAN ID（hex）。`--id` が `18DA` / `18DB` 形式なら自動で決まる。それ以外の ID では指定を推奨 |
| `--timeout FLOAT` | `2.0` | 応答待ちタイムアウト [s] |

**使用例:**

```bash
# ReadDataByIdentifier DID=0xF190 (VIN)
vehicle-diag send uds --config vehicle-diag.yaml --id 18DADAF9 22 F1 90

# DiagnosticSessionControl (ExtendedDiagnosticSession)
vehicle-diag send uds --config vehicle-diag.yaml --id 18DADAF9 10 03

# タイムアウトを 5 秒に延長
vehicle-diag send uds --config vehicle-diag.yaml --id 18DADAF9 --timeout 5.0 22 F1 90
```

**UDS サービス ID 早見表:**

| SID | サービス名 | ペイロード例 |
|-----|-----------|------------|
| `10 01` | DiagnosticSessionControl (Default) | `10 01` |
| `10 03` | DiagnosticSessionControl (Extended) | `10 03` |
| `22 F1 90` | ReadDataByIdentifier (VIN) | `22 F1 90` |
| `3E 00` | TesterPresent | `3E 00` |
| `11 01` | ECUReset (HardReset) | `11 01` |

---

### `vehicle-diag send j1939` — J1939 フレーム送信

PGN / SA / DA から CAN ID を自動計算して送信します。

```
vehicle-diag send j1939 [OPTIONS] DATA_HEX...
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

**CAN ID の自動計算:**

```
29-bit 拡張フレーム = Priority(3bit) | PGN(18bit) | SA(8bit)

例: Priority=6, PGN=0xF004, SA=0xF9, DA=0xDA
  PF=0xF0 < 0xF0 → PDU1形式（DA を PGN の PS バイトに埋め込み）
  → CAN ID = 0x18F0DAF9
```

**使用例:**

```bash
# PDU1形式（DA=0xDA を PGN に埋め込み）
vehicle-diag send j1939 --config vehicle-diag.yaml \
  --pgn F004 --sa F9 --da DA 22 F1 90

# PDU2形式（ブロードキャスト、DA=FF）
vehicle-diag send j1939 --config vehicle-diag.yaml \
  --pgn FECA --sa 00 --da FF FE CA 00 00 00 00 00

# 優先度を変更（デフォルト: 6）
vehicle-diag send j1939 --config vehicle-diag.yaml \
  --pgn F004 --sa F9 --da DA --priority 3 22 F1 90
```

---

### `vehicle-diag send list` — 対話型メッセージ送信

設定ファイルで定義したメッセージ一覧を表示し、番号選択で送信します。周期送信にも対応しています。

```
vehicle-diag send list [OPTIONS]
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
vehicle-diag send list --config vehicle-diag.yaml
```

**操作方法:**

```
No.  名前               CAN-ID      データ         周期
  1  TesterPresent      18DADAF9    02 3E 00         -
  2  ReadVIN            18DADAF9    03 22 F1 90      -
  3  EngineRPM_req      18FF0001    01 0C          100ms
選択 (s=再表示, q=終了) > 1
>> 送信: 18DADAF9  02 3E 00

選択 (s=再表示, q=終了) > 3
>> 周期送信開始: EngineRPM_req (100ms)

選択 (s=再表示, q=終了) > 3
>> 周期送信停止: EngineRPM_req

選択 (s=再表示, q=終了) > q
```

| 入力 | 動作 |
|------|------|
| 番号（例: `1`） | 単発送信（`interval_ms: null` の場合）/ 周期送信トグル（`interval_ms` 指定の場合） |
| `s` | メッセージ一覧を再表示 |
| `q` / Ctrl+C / EOF | 終了（周期送信も全停止） |

---

## 設定ファイル（YAML）

`vehicle-diag live` / `vehicle-diag send` 系コマンド / GUI はすべて YAML 設定ファイルに対応しています。

```bash
# サンプルをコピーして使う
cp examples/vehicle-diag.yaml vehicle-diag.yaml
```

```yaml
# バス接続
interface: virtual   # virtual / pcan / kvaser
channel: 0
bitrate: 500000

# デコード設定（live / send list / GUI で使用）
decode:
  uds: true
  j1939: true

# フィルタ（live コマンド用）
filters:
  direction: null    # null / RX / TX
  ids: []            # 例: [18DADAF9, 18DAF9DA]
  pgns: []           # 例: [FECA, F004]

# 送信メッセージ定義（send list / GUI 送信タブ用）
messages:
  - name: TesterPresent
    can_id: 0x18DADAF9
    data: [0x02, 0x3E, 0x00]
    interval_ms: null      # null=単発送信

  - name: EngineRPM_req
    can_id: 0x18FF0001
    data: [0x01, 0x0C]
    interval_ms: 100       # 100ms 周期で送信（再選択で停止）
```

**CLI オプションは設定ファイルの値を常に上書きできます:**

```bash
# 設定ファイルの interface だけ pcan に上書き
vehicle-diag live --config vehicle-diag.yaml --interface pcan --bitrate 250000
```

詳細なコメント付きサンプルは [`examples/vehicle-diag.yaml`](examples/vehicle-diag.yaml) を参照してください。

---

## ハードウェア接続

| ハードウェア | interface 値 | 追加手順 |
|------------|-------------|---------|
| PEAK PCAN-USB | `pcan` | PCAN ドライバ + `pip install "vehicle-diag[pcan]"` |
| Kvaser | `kvaser` | Kvaser ドライバ + `pip install "vehicle-diag[kvaser]"` |
| 仮想バス（テスト用） | `virtual` | 追加手順なし |

実機接続後は `interface` を変更するだけでコードの変更は不要です:

```bash
# 開発時（仮想バス）
vehicle-diag live --interface virtual

# 実機接続時（PCAN）
vehicle-diag live --interface pcan --channel PCAN_USBBUS1 --bitrate 500000
```

---

## CAN ログの保存

`vehicle-diag live` の `--log-file` オプションで受信ログをファイルに保存できます。保存したファイルは `vehicle-diag replay` / `vehicle-diag analyze` / GUI のログ解析タブでそのまま使えます。

```bash
# 受信しながら candump 形式で保存
vehicle-diag live --config vehicle-diag.yaml --log-file trace.log

# 保存したログを解析
vehicle-diag analyze trace.log

# 保存したログをリプレイ
vehicle-diag replay trace.log --config vehicle-diag.yaml
```

---

## ライセンス

MIT
