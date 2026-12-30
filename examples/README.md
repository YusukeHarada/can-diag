# examples/ — サンプルファイル一覧

vehicle-diag を試すためのサンプルファイルです。  
CAN ハードウェアがなくても、コマンドの動きを確認できます。ただし `virtual` に送ったフレームはどこにも届かないため、`send uds` は応答なしになります。  
Ethernet (DoIP) の診断は、サンプルファイルなしで `vehicle-diag simulate` を使って試せます（[README](../README.md) を参照）。

---

## ファイル一覧

| ファイル | 説明 | 関連コマンド |
|---------|------|------------|
| `vehicle-diag.yaml` | バス接続・送信メッセージの設定ファイルサンプル | 全コマンド |
| `sample.log` | candump 形式のトレースログ | `analyze` / `replay` |
| `sample.asc` | Vector ASC 形式のトレースログ | `analyze` / `replay` |
| `uds_requests.csv` | UDS リクエストの一覧 | `diag batch` |
| `dids.yaml` | 読み出した値を換算する DID 定義ファイル | `diag --did-file` |

---

## クイックスタート

```bash
# 設定ファイルをプロジェクトルートにコピーして編集
cp examples/vehicle-diag.yaml vehicle-diag.yaml

# ASC ファイルをリプレイ（1倍速）
vehicle-diag replay examples/sample.asc --config vehicle-diag.yaml

# candump ログを 2 倍速でリプレイ
vehicle-diag replay examples/sample.log --config vehicle-diag.yaml --speed 2.0

# メッセージ一覧から選択して送信（対話型）
vehicle-diag send list --config vehicle-diag.yaml

# 生フレームを直接送信
vehicle-diag send raw --config vehicle-diag.yaml --id 0x18DADAF9 02 10 01

# UDS サービス送信（ReadDataByIdentifier VIN）
vehicle-diag send uds --config vehicle-diag.yaml --id 0x18DADAF9 22 F1 90

# J1939 フレーム送信
vehicle-diag send j1939 --config vehicle-diag.yaml \
  --priority 6 --pgn 0xDA00 --sa 0xF9 --da 0xDA 02 3E 00
```

---

## sample.log — candump 形式

[candump](https://github.com/linux-can/can-utils) が出力するテキストログ形式です。

```
(タイムスタンプ秒) インターフェース CAN-ID#データ
```

### サンプルの内容

```
(0.000100) vcan0 18DADAF9#0210010000000000
(0.003500) vcan0 18DAF9DA#0250010000000000
(0.050000) vcan0 18DADAF9#100A22F190414243
(0.050020) vcan0 18DAF9DA#3000000000000000
(0.050040) vcan0 18DADAF9#2144454647000000
(0.072000) vcan0 18DAF9DA#0562F190ABCD0000
(0.100000) vcan0 18FECA00#FECA000000000000
(0.200000) vcan0 18FECA00#FECA000000000000
```

| 行 | CAN-ID | 内容 |
|----|--------|------|
| 1 | `18DADAF9` | UDS DiagnosticSessionControl リクエスト（DefaultSession） |
| 2 | `18DAF9DA` | UDS DiagnosticSessionControl ポジティブ応答 |
| 3 | `18DADAF9` | ISO-TP First Frame — ReadDataByIdentifier DID=F190(VIN) |
| 4 | `18DAF9DA` | ISO-TP Flow Control（送信許可） |
| 5 | `18DADAF9` | ISO-TP Consecutive Frame — VINデータ続き |
| 6 | `18DAF9DA` | UDS ReadDataByIdentifier ポジティブ応答 |
| 7-8 | `18FECA00` | J1939 PGN=0xFECA ブロードキャスト（100ms 周期） |

### CAN ID の見方（J1939 29bit 拡張フレーム）

```
0x18DADAF9 を 2進数で展開:
  ビット28-26: 110      → Priority = 6
  ビット25-24: 00       → EDP / DP
  ビット23-16: 11011010 → PF (PDU Format) = 0xDA
  ビット15-8:  11011010 → PS (PDU Specific) = DA(宛先) = 0xDA
  ビット7-0:   11111001 → SA (Source Address) = 0xF9（テスター）
```

---

## sample.asc — Vector ASC 形式

Vector CANalyzer / CANoe が出力するテキストログ形式です。  
vehicle-diag replay はこの形式も直接読み込めます。

### フォーマット

```
<タイムスタンプ>  <チャンネル>  <CAN-ID>x  <Rx|Tx>  d <DLC>  <データ>
```

- 末尾の `x` は 29bit 拡張フレームを示す（なければ 11bit 標準フレーム）
- `Rx` = 受信、`Tx` = 送信

---

## uds_requests.csv — UDS リクエストの一括実行

`vehicle-diag diag batch` で使うサンプルです。`vehicle-diag simulate` に対して、すべて成功します。

```bash
vehicle-diag simulate                                                   # ターミナル 1
vehicle-diag diag --ip 127.0.0.1 batch examples/uds_requests.csv       # ターミナル 2
```

---

## vehicle-diag.yaml — 設定ファイル

設定できる項目をすべて、説明のコメント付きで記載しています。

```yaml
interface: virtual   # 使用する CAN インターフェース
channel: 0
bitrate: 500000

messages:            # vehicle-diag send list で使うメッセージ定義
  - name: TesterPresent
    can_id: 0x18DADAF9
    data: [0x02, 0x3E, 0x00]
    interval_ms: null   # null=単発, 数値=周期送信[ms]
```

設定ファイルの値は CLI オプションで常に上書き可能です。

```bash
# 設定ファイルの interface を pcan に上書き
vehicle-diag replay examples/sample.asc \
  --config vehicle-diag.yaml --interface pcan --bitrate 250000
```

---

## 実際の CAN バスに接続する場合

HW ドライバのインストール後、`interface` を変更するだけでコードの変更は不要です。

| ハードウェア | interface 値 | 追加インストール |
|------------|-------------|----------------|
| PEAK PCAN-USB | `pcan` | `pip install ".[pcan]"` + PCANドライバ |
| Kvaser | `kvaser` | `pip install ".[kvaser]"` + Kvaserドライバ |
| 仮想バス（テスト用） | `virtual` | 不要 |
