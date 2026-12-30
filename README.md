# vehicle-diag

車載ネットワークの解析・診断ツール。CAN ログの解析と送受信、CAN / Ethernet (DoIP) での ECU 診断を、CLI と GUI で行えます。

> 旧名称は `can-diag` です。コマンド名・パッケージ名（`vehicle_diag`）とも変更しました。設定ファイルの形式は変わらないため、既存の YAML は `--config` でそのまま使えます。

## 対応範囲

| | CAN | Ethernet (DoIP) |
|---|---|---|
| ECU 診断（サービス別のコマンド） | `diag --id` | `diag --ip` |
| 任意の UDS リクエストの送信 | `send uds` / `diag batch` | `diag batch` |
| ECU シミュレータ | `simulate --id` | `simulate` |
| 受信・ログ解析・リプレイ | 対応 | 未対応 |
| J1939 | 対応 | — |
| GUI | 対応 | 診断のみ |

[uds-client](https://github.com/YusukeHarada/uds-client) と [uds-diag-tool-sub](https://github.com/YusukeHarada/uds-diag-tool-sub) の機能は、このリポジトリに統合しました。コマンドの対応は[旧ツールからの移行](#旧ツールからの移行)を参照してください。

---

## 目次

- [特徴](#特徴)
- [インストール](#インストール)
- [クイックスタート](#クイックスタートハードウェア不要)
- [GUI](#gui--vehicle-diag-gui)
- [コマンドリファレンス](#コマンドリファレンス)
  - [analyze — オフラインログ解析](#vehicle-diag-analyze--オフラインログ解析)
  - [live — リアルタイム受信](#vehicle-diag-live--リアルタイム受信)
  - [replay — ログリプレイ](#vehicle-diag-replay--ログリプレイ)
  - [send raw — 生フレーム送信](#vehicle-diag-send-raw--生フレーム送信)
  - [send uds — UDS 送信](#vehicle-diag-send-uds--uds-送信)
  - [send j1939 — J1939 フレーム送信](#vehicle-diag-send-j1939--j1939-フレーム送信)
  - [send list — 対話型送信](#vehicle-diag-send-list--対話型メッセージ送信)
  - [diag — ECU 診断](#vehicle-diag-diag--ecu-診断)
  - [simulate — ECU シミュレータ](#vehicle-diag-simulate--ecu-シミュレータ)
- [設定ファイル](#設定ファイルyaml)
- [ハードウェア接続](#ハードウェア接続)
- [CAN ログの保存](#can-ログの保存)
- [旧ツールからの移行](#旧ツールからの移行)
- [開発](#開発)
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
| **ECU 診断 (CAN / DoIP)** | セッション切り替え、DID 読み書き、DTC、ルーチン制御など 8 サービス。CSV での一括実行 |
| **ECU シミュレータ** | 実 ECU なしで診断を試せる |
| **フレーム送信** | 生フレーム / UDS(ISO-TP) / J1939 の送信 |
| **ログリプレイ** | ログファイルを時刻順に再生して送信 |
| **対話型送信** | メッセージ一覧から選択・周期送信 |
| **GUI** | PySide6 製のデスクトップ GUI（オプション） |
| **CLI / CI 対応** | GUI なしでも全 CLI 機能を利用可能。CI パイプラインでそのまま使用可 |
| **クロスプラットフォーム** | macOS / Windows / Linux 対応 |

---

## インストール

Python 3.11 以上が必要です。PyPI には公開していないため、リポジトリから入れます。

```bash
git clone https://github.com/YusukeHarada/vehicle-diag.git
cd vehicle-diag

pip install .              # CLI のみ（CAN・DoIP の全コマンド）
pip install ".[gui]"       # GUI も使う場合
pip install ".[pcan]"      # PEAK PCAN-USB を使う場合
pip install ".[kvaser]"    # Kvaser を使う場合
pip install ".[multicast]" # ハードウェアなしで CAN 診断を試す場合
pip install ".[gui,pcan]"  # 組み合わせ
```

`can-diag` を入れていた環境では、先に `pip uninstall can-diag` を実行してください。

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

# 4. Ethernet (DoIP) の ECU 診断を試す（別のターミナルで simulate を起動しておく）
vehicle-diag simulate
vehicle-diag diag --ip 127.0.0.1 rdbi F190

# 5. GUI を起動（pip install ".[gui]" が必要）
vehicle-diag gui
```

---

## GUI — `vehicle-diag gui`

```bash
pip install ".[gui]"
vehicle-diag gui
```

### 画面構成

```
┌─────────────────────────────────────────────────────────────────────┐
│ interface: [virtual ▾]  channel: [0]  bitrate: [500000 bps]         │
│                                      [▶ 開始]  [■ 停止]             │
├──────────────────────────────────────────────────────────────────────┤
│  [Trace]  [統計]  [送信]  [診断]  [ログ解析]                         │
├──────────────────────────────────────────────────────────────────────┤
│ (選択したタブのコンテンツ)                                            │
└──────────────────────────────────────────────────────────────────────┘
```

### タブ機能

| タブ | 機能 |
|-----|------|
| **Trace** | 送受信フレームの一覧をリアルタイム表示。CAN-ID フィルタ・UDS/J1939 デコード・自動スクロール |
| **統計** | フレーム数（合計/RX/TX/エラー）・バスロードメーター（直近 1 秒） |
| **送信** | Raw / UDS(ISO-TP) / J1939 フレームの送信フォーム。UDS は応答をデコードして表示 |
| **診断** | CAN / DoIP で ECU に接続し、`diag` と同じ 8 サービスを実行。セッションの維持、送受信ログの記録 |
| **ログ解析** | ファイル選択 → オフライン解析 → 統計サマリー＋デコード結果テーブル表示 |

### 操作手順

1. ツールバーで `interface` / `channel` / `bitrate` を設定
2. **▶ 開始** をクリックして CAN バスに接続
3. Trace タブでフレームをリアルタイム確認
4. **■ 停止** で切断

### 診断タブの使い方

1. CAN の場合は、先にツールバーの **▶ 開始** で接続する（DoIP では不要）
2. 「接続方式」を選び、CAN ID または IP アドレスを入力して **接続** をクリック
3. サービスを選んで **実行** をクリック

切断するまで 1 つの接続を使い続けます。切り替えたセッションを保ちたい場合は「セッションを維持」にチェックを入れてください（ECU のセッションは、通常 5 秒間通信がないと既定に戻ります）。

CSV での一括実行は CLI の `diag batch` を使ってください。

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
vehicle-diag 0.1.0  |  Input: sample.asc  |  Frames: 8  |  Duration: 0.200s
──────────────────────────────────────────────────────────────────────────────
   TIMESTAMP  DIR  CAN-ID      DECODE
──────────────────────────────────────────────────────────────────────────────
    0.000100  RX   18DADAF9    J1939  PGN=0xDA00  SA=0xF9  DA=0xDA  Priority=6  [ISO-TP SF]  02 10 01 00 00 00 00 00
                               UDS    >> DiagnosticSessionControl  REQ  subFn=0x01
    0.003500  TX   18DAF9DA    J1939  PGN=0xDA00  SA=0xDA  DA=0xF9  Priority=6  [ISO-TP SF]  02 50 01 00 00 00 00 00
                               UDS    << DiagnosticSessionControl  RSP [POS]  data=01
...（省略）
    0.200000  RX   18FECA00    J1939  PGN=0xFECA  SA=0x00  DA=FF (broadcast)  Priority=6  FE CA 00 00 00 00 00 00
──────────────────────────────────────────────────────────────────────────────
[STATS] Busload: 0.6% avg  |  Max: 1.6%  |  Errors: 0  |  Frames: 8
[UDS]   リクエスト: 2  |  NRC検出: 0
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
| `--id TEXT` | — | 送信先 CAN ID（hex）**必須**。`7FF` 以下なら 11-bit で送信 |
| `--response-id TEXT` | 自動 | 応答の CAN ID（hex）。`--id` が `18DA` / `18DB` 形式か `7E0`〜`7E7` / `7DF` なら自動で決まる。それ以外の ID では指定を推奨 |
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

ECU が NRC 0x78（応答保留）を返した場合は、それも表示したうえで最終応答を待ちます。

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

PDU1 形式 (PF < 0xF0): PGN の下位 8 ビットに DA が入る
  Priority=6, PGN=0xDA00, SA=0xF9, DA=0xDA → CAN ID = 0x18DADAF9

PDU2 形式 (PF >= 0xF0): ブロードキャスト。DA は使われない
  Priority=6, PGN=0xF004, SA=0xF9          → CAN ID = 0x18F004F9
```

**使用例:**

```bash
# PDU1形式（DA=0xDA を PGN に埋め込み）
vehicle-diag send j1939 --config vehicle-diag.yaml \
  --pgn DA00 --sa F9 --da DA 02 3E 00

# PDU2形式（ブロードキャスト、DA=FF）
vehicle-diag send j1939 --config vehicle-diag.yaml \
  --pgn FECA --sa 00 --da FF FE CA 00 00 00 00 00

# 優先度を変更（デフォルト: 6）
vehicle-diag send j1939 --config vehicle-diag.yaml \
  --pgn DA00 --sa F9 --da DA --priority 3 02 3E 00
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

### `vehicle-diag diag` — ECU 診断

CAN (ISO-TP) または Ethernet (DoIP) で ECU に接続し、UDS サービスを実行します。サブコマンドは共通で、接続先は `--id`（CAN）か `--ip`（DoIP）のどちらかで選びます。

```
vehicle-diag diag --ip <IP> [OPTIONS] <サブコマンド> [引数]
vehicle-diag diag --id <CAN ID> [OPTIONS] <サブコマンド> [引数]
```

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `--ip TEXT` | — | [DoIP] ECU の IP アドレス |
| `--port INTEGER` | `13400` | [DoIP] ポート |
| `--source-address HEX` | `0E00` | [DoIP] テスターの論理アドレス |
| `--target-address HEX` | `1000` | [DoIP] ECU の論理アドレス |
| `--id HEX` | — | [CAN] リクエストの CAN ID。`7FF` 以下なら 11-bit で送信 |
| `--response-id HEX` | 自動 | [CAN] 応答の CAN ID。下表の形式以外では必須 |
| `--interface` / `--channel` / `--bitrate` | `virtual` / `0` / `500000` | [CAN] 接続する CAN バス |
| `--config PATH` | — | [CAN] 設定ファイル（YAML）。接続先の指定に使う |
| `--timeout FLOAT` | `2.0` | 応答待ちタイムアウト [s] |
| `--log-file PATH` | — | 送受信ログの追記先（JSON Lines） |

これらは `diag` の直後、サブコマンドより前に指定します。

`--response-id` を省略した場合、応答の CAN ID は次のように決まります。

| `--id` | 応答の CAN ID | 種類 |
|--------|--------------|------|
| `18DA<宛先><送信元>` | `18DA<送信元><宛先>` | 29-bit 物理アドレス |
| `18DB<宛先><送信元>` | `18DA<送信元>` で始まる ID | 29-bit 機能アドレス |
| `7E0`〜`7E7` | `7E8`〜`7EF`（+8） | 11-bit 物理アドレス |
| `7DF` | `7E8`〜`7EF` | 11-bit 機能アドレス |

機能アドレスでは複数の ECU が応答することがありますが、表示するのは最初の応答だけです。

コマンドごとに接続し直すため、`session` で切り替えたセッションは次のコマンドまで続かないことがあります。続けて実行したい場合は `diag batch` か GUI の診断タブを使ってください。

| サブコマンド | SID | 使用例 |
|------------|-----|-------|
| `session` | 0x10 DiagnosticSessionControl | `session 03` |
| `reset` | 0x11 ECUReset | `reset hard` / `key-off-on` / `soft` |
| `clear-dtc` | 0x14 ClearDiagnosticInformation | `clear-dtc --group FFFFFF` |
| `read-dtc` | 0x19 ReadDTCInformation (0x02 / 0x0A) | `read-dtc --subfn 02 --mask FF` |
| `rdbi` | 0x22 ReadDataByIdentifier | `rdbi F190` |
| `wdbi` | 0x2E WriteDataByIdentifier | `wdbi F190 --data 4E4557` |
| `routine` | 0x31 RoutineControl | `routine 01 0201` |
| `tester-present` | 0x3E TesterPresent | `tester-present --suppress` |
| `batch` | 任意（CSV で指定） | `batch requests.csv` |

```bash
# PEAK PCAN-USB で接続した ECU の VIN を読む
vehicle-diag diag --interface pcan --channel PCAN_USBBUS1 --id 18DADAF9 rdbi F190

# 接続先を設定ファイルから読む
vehicle-diag diag --config vehicle-diag.yaml --id 7E0 session 03
```

**出力例:**

```
$ vehicle-diag diag --ip 127.0.0.1 read-dtc
[OK]  ReadDTCInformation subFn=0x02  件数=2
      DTC=0x012345  status=0x08
      DTC=0x00ABCD  status=0x09

$ vehicle-diag diag --ip 127.0.0.1 rdbi 9999
[NRC] ReadDataByIdentifier DID=0x9999  NRC=0x31 (requestOutOfRange)
```

ECU が NRC 0x78（応答保留）を返した場合は、最終応答が届くまで待ちます。0x78 を受けるたびに最大 5 秒待ちます。

| 終了コード | 意味 |
|-----------|------|
| `0` | 成功 |
| `1` | 接続エラー、タイムアウト、値の誤り |
| `2` | ECU が否定応答を返した（存在しないオプションなど、コマンドの書き間違いも `2`） |

**ログの形式:**

```json
{"timestamp": "2026-12-30T04:33:00.338878+00:00", "event": "uds_tx", "direction": "TX", "sid": "0x22", "raw_hex": "22 99 99"}
{"timestamp": "2026-12-30T04:33:00.382896+00:00", "event": "uds_rx", "direction": "RX", "sid": "0x22", "raw_hex": "7F 22 31", "nrc": "0x31", "nrc_message": "requestOutOfRange"}
```

#### `diag batch` — CSV での一括実行

CSV に書いたリクエストを上から順に、1 回の接続で実行します。CAN でも DoIP でも使えます。

```bash
# 内容の確認だけ（ECU には接続しない）
vehicle-diag diag batch examples/uds_requests.csv --dry-run

# 実行して結果を CSV に保存
vehicle-diag diag --ip 127.0.0.1 batch examples/uds_requests.csv --output result.csv
```

**入力 CSV**（値はすべて 16 進数。`0x` は省略可）:

```csv
service_id,did,payload_hex
0x10,,03
0x22,0xF190,
0x2E,0xF190,4E 45 57
0x31,,01 02 01
```

| 列 | 説明 |
|----|------|
| `service_id` | サービス ID |
| `did` | DID。`22` / `24` / `2E` / `2F` でのみ指定 |
| `payload_hex` | 続くデータ。サブファンクションもここに書く |

送信前に全行を確認し、未対応の SID・短すぎるデータ・規格にないサブファンクションが 1 つでもあれば、何も送らずに行番号付きで報告します。

| オプション | 説明 |
|-----------|------|
| `--output PATH` | 結果の出力先（CSV）。既存のファイルは上書き |
| `--stop-on-error` | 否定応答やタイムアウトで中止する（既定では次の行へ進む） |
| `--dry-run` | 確認だけ行う |
| `--skip-check` | 規格にない SID や値も送る（ECU の異常系を試す場合） |

**出力 CSV:** `line`（入力の行番号）、`request_hex`、`status`、`response_hex`、`nrc`、`message`

| `status` | 意味 |
|----------|------|
| `positive` | 肯定応答 |
| `negative` | 否定応答 |
| `suppressed` | 応答抑制を指定し、否定応答も返らなかった |
| `error` | タイムアウトなどの通信エラー。接続が切れた場合は、以降の行を実行しない |

終了コードは、エラーが 1 件でもあれば `1`、否定応答だけなら `2`、すべて成功なら `0` です。

---

### `vehicle-diag simulate` — ECU シミュレータ

実 ECU なしで `diag` を試すための疑似 ECU です。`diag` の 8 サービスに応答します。既定では DoIP、`--id` を指定すると CAN で動作します。

```bash
vehicle-diag simulate               # 127.0.0.1:13400
vehicle-diag simulate --port 13401
vehicle-diag simulate --pending 2   # 応答の前に NRC 0x78 を 2 回返す
```

CAN で試す場合は、`udp_multicast` インターフェースを使うとハードウェアが不要です（`pip install ".[multicast]"` が必要）。`virtual` は 1 つのプロセスの中でしか通信できないため、別々のターミナルでは使えません。

```bash
# ターミナル 1
vehicle-diag simulate --interface udp_multicast --channel 239.74.163.2 --id 7E0

# ターミナル 2
vehicle-diag diag --interface udp_multicast --channel 239.74.163.2 --id 7E0 rdbi F190
```

| 種類 | 内容 |
|------|------|
| 論理アドレス（DoIP） | `1000` |
| DID | `F190` VIN（書き込み可）、`F18C` シリアル番号、`F186` 現在のセッション |
| セッション | `01` / `02` / `03` |
| ルーチン | `0201` / `FF00` |
| DTC | `012345`（status 08）、`00ABCD`（status 09） |

---

## 設定ファイル（YAML）

`vehicle-diag live` / `replay` / `send` / `diag` / `simulate` の各コマンドは、YAML 設定ファイルに対応しています（GUI は未対応）。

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
| PEAK PCAN-USB | `pcan` | PCAN ドライバ + `pip install ".[pcan]"` |
| Kvaser | `kvaser` | Kvaser ドライバ + `pip install ".[kvaser]"` |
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

## 旧ツールからの移行

旧ツールのコマンドは残していません。次のように置き換えてください。

### uds-client

| 旧 | 新 |
|----|----|
| `python main.py --ip <IP> rdbi F190` | `vehicle-diag diag --ip <IP> rdbi F190`（他のサブコマンドも同じ名前） |
| `--logfile` | `--log-file`（指定したときだけ記録） |
| `python ecu_simulator.py` | `vehicle-diag simulate` |
| `python gui_main.py` | `vehicle-diag gui` の「診断」タブ |

### uds-diag-tool-sub（`udsdiag`）

| 旧 | 新 |
|----|----|
| `client --transport ethernet --mode live --doip --host <IP> --doip-target-address 0x0001 --input a.csv --output b.csv` | `diag --ip <IP> --target-address 0001 batch a.csv --output b.csv` |
| `client --transport j1939 --mode live --interface can0 --response-can-id 0x18DAF9DA ...` | `diag --interface socketcan --channel can0 --id 18DADAF9 batch a.csv --output b.csv` |
| `client --mode simulate`（送信せずに確認） | `diag batch a.csv --dry-run` |
| `server` / `serve`（疑似応答） | `simulate`（応答内容の指定は不可） |
| `receive`、DoIP でない独自の UDP 通信 | 廃止 |

入力 CSV はそのまま使えますが、次の点が変わります。

- 数値は常に 16 進数として読む（旧ツールは `0x` のない値を 10 進数として読んでいた）
- `0x14` は `payload_hex` に対象グループが必要（全消去は `FF FF FF`）
- `0x3E` の `01` はエラーになる。応答を抑制する場合は `80` を指定する
- 出力 CSV の列が変わった

---

## 開発

```bash
pip install -e ".[dev]"

ruff check src tests   # lint
mypy                   # 型チェック（strict）
pytest                 # テスト（GUI を除きカバレッジ 100% 必須）
```

GUI のテスト（`tests/test_gui.py`）は、`pip install -e ".[dev,gui]"` で PySide6 を入れた場合だけ実行されます。画面のない環境でも動きます。

CI でも同じ内容を Python 3.11 / 3.12 で実行し、GUI のテストは別のジョブで実行します。設計とコーディングのルールは [CLAUDE.md](CLAUDE.md) にまとめています。

---

## ライセンス

[MIT](LICENSE)
