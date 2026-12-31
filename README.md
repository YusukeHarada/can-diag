# vehicle-diag

車載ネットワークの解析・診断ツール。CAN ログの解析と送受信、CAN / Ethernet (DoIP) での ECU 診断を、CLI と GUI で行えます。

CAN のハードウェアや実 ECU がなくても、付属のサンプルとシミュレータで試せます。

## 何ができるか

| やりたいこと | 使うもの |
|---|---|
| ECU の情報を読む、DTC を読む・消す | [`diag`](#vehicle-diag-diag--ecu-診断) または [GUI](#gui--vehicle-diag-gui) の診断タブ |
| 複数の診断要求をまとめて実行する | [`diag batch`](#diag-batch--csv-での一括実行) |
| CAN の通信を見る・記録する | [`live`](#vehicle-diag-live--リアルタイム受信) または GUI の Trace タブ |
| 記録した CAN ログを調べる | [`analyze`](#vehicle-diag-analyze--オフラインログ解析) または GUI のログ解析タブ |
| 記録した CAN ログを流し直す | [`replay`](#vehicle-diag-replay--ログリプレイ) |
| CAN フレームを自由に送る | [`send`](#vehicle-diag-send-raw--生フレーム送信) または GUI の送信タブ |
| 実 ECU なしで診断を試す | [`simulate`](#vehicle-diag-simulate--ecu-シミュレータ) |

診断は CAN と Ethernet (DoIP) の両方に対応しています。それ以外の機能は CAN 専用です。

## 目次

- [インストール](#インストール)
- [まず試す（ハードウェア不要）](#まず試すハードウェア不要)
- [実際の ECU につなぐ](#実際の-ecu-につなぐ)
- [困ったときは](#困ったときは)
- [GUI](#gui--vehicle-diag-gui)
- [コマンドリファレンス](#コマンドリファレンス)
  - [devices — CAN 機器の一覧](#vehicle-diag-devices--can-機器の一覧)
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
- [開発](#開発)
- [ライセンス](#ライセンス)

---

## インストール

Python 3.11 以上が必要です。PyPI には公開していないため、リポジトリから入れます。

```bash
git clone https://github.com/YusukeHarada/vehicle-diag.git
cd vehicle-diag

python -m venv .venv              # 専用の環境を作る
source .venv/bin/activate         # macOS / Linux
.venv\Scripts\activate            # Windows（上の行の代わりに実行）

pip install ".[gui]"              # GUI とすべてのコマンド
vehicle-diag --version            # 確認
```

新しいターミナルを開いたら、毎回 `activate` の行を実行してください。

使うものに応じて `[ ]` の中を変えます（例: `".[gui,pcan]"`）。GUI が不要なら `pip install .` だけで構いません。

| 指定 | 用途 |
|------|------|
| `gui` | GUI |
| `pcan` | PEAK PCAN-USB |
| `kvaser` | Kvaser |
| `multicast` | ハードウェアなしで CAN 通信を試す |

更新するときは、`git pull` のあとに同じ `pip install` をもう一度実行します。

---

## まず試す（ハードウェア不要）

### 1. ECU を診断する

ターミナルを 2 つ使います。1 つ目でシミュレータを起動し、そのままにしておきます。

```bash
vehicle-diag simulate
```

2 つ目で、ECU から VIN（車両識別番号）を読みます。

```bash
vehicle-diag diag --ip 127.0.0.1 rdbi F190
```

次のように表示されれば成功です。`Data=` の後が読み出した値（16 進数）で、文字として読める場合は `" "` の中にも表示します。

```
[OK]  ReadDataByIdentifier DID=0xF190  Data=53 49 4D 56 49 4E 30 30 30 30 30 30 30 30 30 30 31  "SIMVIN00000000001"
```

シミュレータは Ctrl+C で止めます。

### 2. 同じことを GUI でする

`simulate` を起動したまま、2 つ目のターミナルで GUI を開きます。

```bash
vehicle-diag gui
```

「診断」タブで接続方式を **Ethernet (DoIP)** にし、**接続** → **実行** の順にクリックします。画面付きの説明は [GUI](#診断--ecu-を診断する) の章にあります。

### 3. CAN ログを解析する

```bash
vehicle-diag analyze examples/sample.asc
```

### 4. CAN の受信表示を試す

`pip install ".[multicast]"` が必要です。1 つ目のターミナルで受信を始めます。

```bash
vehicle-diag live --interface udp_multicast --channel 239.74.163.2
```

2 つ目でサンプルのログを流すと、1 つ目に表示されます。

```bash
vehicle-diag replay examples/sample.asc --interface udp_multicast --channel 239.74.163.2
```

> CAN のコマンドで `--interface` を省略すると `virtual`（仮想バス）になります。`virtual` は 1 つのプロセスの中でしか通信できないため、送っても他のターミナルや ECU には届きません。省略したときは注意を表示します。

---

## 実際の ECU につなぐ

> **注意:** 送信系のコマンド（`send`、`replay`、`diag` の書き込み・リセット・DTC 消去・ルーチン）は ECU の動作や記録を変えることがあります。走行中の車両では使わず、最初は読み出しだけで確認してください。

### CAN

1. ドライバを入れて機器をつなぎ、`--interface` と `--channel` を確認する（CAN には何も送りません）

   ```
   $ vehicle-diag devices
   interface  channel        serial     name
   vector     0              12345      VN1610 Channel 1
   vector     1              12345      VN1610 Channel 2

   受信を試す例（通信速度は車両に合わせる）:
     vehicle-diag live --interface vector --serial 12345 --channel 0 --bitrate 500000
   ```

   VN1610 の例です。他の機器の例は[機器ごとの選び方](#機器ごとの選び方)にあります。

   どのチャンネルに配線されているか分からない場合は、手順 2 を順に試し、フレームが流れる方を使います。

   | ハードウェア | `--interface` | `--channel` の例 | 必要なもの |
   |------------|--------------|-----------------|-----------|
   | PEAK PCAN-USB | `pcan` | `PCAN_USBBUS1` | PCAN ドライバ、`pip install ".[pcan]"` |
   | Kvaser | `kvaser` | `0` | Kvaser ドライバ、`pip install ".[kvaser]"` |
   | Vector VN1610 / VN1630 など（Windows） | `vector` | `0`（CAN 1） | Vector のドライバと XL Driver Library |
   | SocketCAN（Linux） | `socketcan` | `can0` | `sudo ip link set can0 up type can bitrate 500000` |

2. 受信だけで、接続と通信速度が正しいことを確かめる（フレームが流れれば正常）

   ```bash
   vehicle-diag live --interface pcan --channel PCAN_USBBUS1 --bitrate 500000
   ```

3. VIN を読む。`--id` には ECU のリクエスト CAN ID を指定する

   ```bash
   vehicle-diag diag --interface pcan --channel PCAN_USBBUS1 --bitrate 500000 --id 7E0 rdbi F190
   ```

#### 機器ごとの選び方

`vehicle-diag devices` の表示例と、そのときの指定です（機器の名前や番号は一例です）。

**PEAK PCAN-USB**: `channel` は `PCAN_USBBUS1` のような名前です。2 台目は `PCAN_USBBUS2` になります。

```
interface  channel        serial     name
pcan       PCAN_USBBUS1   -          PCAN-USB
```

```bash
vehicle-diag live --interface pcan --channel PCAN_USBBUS1 --bitrate 500000
```

**Kvaser**: `channel` は `0` から始まる番号です。シリアル番号は機器を見分けるための表示で、指定は不要です。

```
interface  channel        serial     name
kvaser     0              67890      Kvaser Leaf Light v2
```

```bash
vehicle-diag live --interface kvaser --channel 0 --bitrate 500000
```

**SocketCAN（Linux）**: `channel` は `can0` のような名前です。通信速度は OS 側の設定が使われるため、先に設定しておきます（`--bitrate` では変わりません）。

```
interface  channel        serial     name
socketcan  can0           -
```

```bash
sudo ip link set can0 up type can bitrate 500000
vehicle-diag live --interface socketcan --channel can0
```

GUI では、**機器を選ぶ** をクリックすると同じ内容が一覧に出ます。選ぶと `interface` と `channel` が入力されます。

![PEAK、Kvaser、SocketCAN の機器が並んだ一覧（見本）](docs/images/gui-devices.png)

複数のメーカーの機器をつないでいる場合は、すべて一覧に出ます。ドライバが用意する仮想チャンネル（名前に Virtual と付くもの）が出ることもありますが、実際の CAN にはつながらないため、選ばないでください。

#### Vector の機器を使う場合

次のどちらかの方法で機器を選びます。`--channel` は `0` が CAN 1、`1` が CAN 2 です。

- **シリアル番号で選ぶ**: `--serial` に、`vehicle-diag devices` か Vector Hardware Config に表示される番号を指定する（割り当ての設定は不要）

  ```bash
  vehicle-diag live --interface vector --serial 12345 --channel 0 --bitrate 500000
  ```

- **割り当てで選ぶ**: Vector Hardware Config でアプリケーション「CANalyzer」のチャンネルに機器を割り当て、`--serial` を付けずに実行する。別のアプリケーション名を使う場合は `--app-name` で指定する

GUI での手順は、[VN1610 をつないで VIN を読むまで](#vn1610-をつないで-vin-を読むまで)にまとめています。GUI ではアプリケーション名を指定できず、シリアル番号が空欄の場合は、「CANalyzer」の割り当てを使います。

CANoe / CANalyzer と同時に使う場合は、通信速度を同じにしてください。CAN FD には対応していません。Vector の機器では、実機での動作をまだ確認していません。

### Ethernet (DoIP)

ECU の IP アドレスと論理アドレスを指定します。

```bash
vehicle-diag diag --ip 192.168.0.10 --target-address 1000 rdbi F190
```

### 接続先を設定ファイルに書く

毎回同じ ECU につなぐ場合は、接続先を設定ファイルに書いておくと、コマンドが短くなります。

```yaml
# ecu.yaml（DoIP の例）
diag:
  ip: 192.168.0.10
  target_address: 0x1000
```

```yaml
# ecu.yaml（CAN の例）
interface: pcan
channel: PCAN_USBBUS1
bitrate: 500000
diag:
  id: 0x7E0
```

```bash
vehicle-diag diag --config ecu.yaml rdbi F190
```

`--ip` や `--id` などのオプションを付けると、設定ファイルより優先されます。

### 読み出した値を換算する

DID ごとの換算方法を DID 定義ファイルに書くと、値を読める形で表示します。

```yaml
# dids.yaml
0xF405: {name: 冷却水温, type: uint8, offset: -40, unit: ℃}
0xF40C: {name: エンジン回転数, type: uint16, scale: 0.25, unit: rpm}
```

```
$ vehicle-diag diag --ip 127.0.0.1 --did-file dids.yaml rdbi F405
[OK]  ReadDataByIdentifier DID=0xF405  Data=5A  冷却水温=50 ℃
```

毎回使う場合は、設定ファイルの `diag:` に `did_file: dids.yaml` と書きます（設定ファイルのある場所からの相対パス）。`diag batch` と、GUI の診断タブでも使えます。複数の項目を含む DID や、値の意味（0 = 停止 など）の書き方は [examples/dids.yaml](examples/dids.yaml) を見てください。ビット単位の項目には対応していません。

CAN ID や論理アドレスなど、事前に調べる項目は [UDS 通信仕様 記入シート](docs/uds-spec-sheet.md)にまとめています。

---

## 困ったときは

よくあるエラーでは、メッセージの下に「確認:」として確かめることを表示します。

| 表示・症状 | 確認すること |
|-----------|-------------|
| `応答がありません` / `タイムアウト` | `--interface` の指定漏れ（省略すると `virtual`）、通信速度、CAN ID、ECU の電源。`live` でフレームが見えるかを先に確かめる |
| `[NRC] ... requestOutOfRange` | 通信は正常。その DID やルーチンに ECU が対応していない |
| `[NRC] ... InActiveSession` | 今のセッションでは使えない。`diag batch` か GUI で、セッションを切り替えてから続けて実行する |
| `[NRC] ... securityAccessDenied` | セキュリティ解除（0x27）が必要。このツールは未対応 |
| `No such option '--ip'` | `--ip` などの接続先は `diag` の直後に書く（`diag --ip ... rdbi F190`） |

---

## GUI — `vehicle-diag gui`

```bash
pip install ".[gui]"
vehicle-diag gui
```

画面は 5 つのタブに分かれています。

| タブ | 用途 | CAN の接続 |
|-----|------|-----------|
| [**診断**](#診断--ecu-を診断する) | ECU の読み出し・書き込み・DTC・ルーチンなど。CSV 一括実行もここ | CAN で診断する場合だけ必要 |
| [**Trace**](#trace--can-の通信を見る) | 流れているフレームの一覧 | 必要 |
| **統計** | フレーム数と、直近 1 秒のバスロード | 必要 |
| [**送信**](#送信--フレームを送る) | Raw / UDS / J1939 のフレームを 1 つ送る | 必要 |
| [**ログ解析**](#ログ解析--保存したログを見る) | 保存済みのログファイルを解析する | 不要 |

ツールバーと、送信・診断タブの接続先や CAN ID は、終了時に保存され、次に起動したときに戻ります。以下の画面は、シミュレータにつないだ例です。

### VN1610 をつないで VIN を読むまで

CAN 機器を使って ECU を診断するときの、始めから終わりまでの手順です。PEAK や Kvaser などでも、手順 1 で選ぶ機器が違うだけで、同じように操作できます（一覧の例は[機器ごとの選び方](#機器ごとの選び方)）。

> 画面は見本の機器と疑似 ECU で撮影したものです。機器の名前やシリアル番号は、実際の表示と異なることがあります。

**CAN につなぐ**

![機器の一覧を開いたところ](docs/images/gui-vn1610-select.png)

1. **機器を選ぶ** をクリックし、使うチャンネルを選ぶ（Channel 1 が CAN 1）。`interface`、`channel`、シリアル番号が入力される

![接続してフレームを受信しているところ](docs/images/gui-vn1610-start.png)

2. `bitrate` を車両の通信速度に合わせる
3. **開始** をクリックする
4. Trace タブにフレームが流れることを確かめる。流れない場合は、**停止** をクリックし、もう一方のチャンネルか別の通信速度で試す

**VIN を読む**

![診断タブで VIN を読んだところ](docs/images/gui-vn1610-diag.png)

5. 診断タブを開き、接続方式が **CAN** になっていることを確かめて、リクエスト CAN ID を入力する。応答 CAN ID は、通常は空欄でよい
6. **接続** をクリックする（この時点では ECU に何も送らない）
7. サービスが `0x22 ReadDataByIdentifier` になっていることを確かめて、DID に `F190` を入力する
8. **実行** をクリックする
9. `[OK]` に続けて VIN が表示される。`応答がない` と表示される場合は、リクエスト CAN ID と ECU の電源を確かめる

### 診断 — ECU を診断する

![診断タブ。番号は下の手順に対応](docs/images/gui-diag.png)

1. **接続方式** を選び、IP アドレスまたは CAN ID を入力する
   - CAN の場合は、先に[ツールバーで CAN に接続](#trace--can-の通信を見る)しておく（Ethernet では不要）
   - 値を単位付きで表示したいときは、[DID 定義ファイル](#読み出した値を換算する)を指定する
2. **接続** をクリックする
3. サービスを選び、DID などを入力する
4. **実行** をクリックする
5. 結果を確認する

| 結果の表示 | 意味 |
|-----------|------|
| `[OK]` | 成功 |
| `[NRC]` | ECU が要求を断った。理由が続けて表示される |
| `[ERROR]` | 応答なし、接続の失敗、入力の誤りなど |

接続先を変えるときは、**切断** をクリックすると入力欄が使えるようになります。

切り替えたセッションを保ちたい場合は、**セッションを維持** にチェックを入れてください（ECU のセッションは、通常 5 秒間通信がないと既定に戻ります）。

#### CSV 一括実行

![CSV 一括実行。番号は下の手順に対応](docs/images/gui-batch.png)

1. サービスの一覧の最後にある **CSV 一括実行** を選ぶ
2. 実行する CSV を選ぶ（書き方は [`diag batch`](#diag-batch--csv-での一括実行) と同じ）
3. 結果を残す場合は、保存先を指定する（既存のファイルは上書き）
4. **実行** をクリックする。送信前に全行を確認し、誤りがあれば何も送らない
5. 途中で止めるときは **中止** をクリックする（実行済みの操作は取り消せない）

### Trace — CAN の通信を見る

![Trace タブ。番号は下の手順に対応](docs/images/gui-trace.png)

1. **機器を選ぶ** をクリックし、一覧から機器を選ぶ。`interface` と `channel`（Vector ではシリアル番号も）が入力される（自分で入力する場合の値は[機器ごとの表](#can)を参照）
2. `bitrate` を車両の通信速度に合わせる
3. **開始** をクリックする。接続すると、フレームが届いた順に表示される
4. 終わるときは **停止** をクリックする

送信したフレームは青、受信したフレームは緑で表示します。複数のフレームに分かれた UDS のメッセージは、最後のフレームの行に全体の内容を表示します。

**データ** の列には、フレームの中身を 16 進数でそのまま表示します。UDS でも J1939 でもないフレームは、デコード欄が空欄になります。列に収まらない内容は、マウスを重ねると全体を読めます。

**CAN-IDフィルタ** に ID を 16 進数で入力すると（例: `7E8`）、それ以降に届くフレームを、その ID のものだけに絞って表示します。

### 送信 — フレームを送る

![送信タブ。番号は下の手順に対応](docs/images/gui-send.png)

先に、ツールバーの **開始** で CAN に接続します。

1. 送信種別（Raw / UDS / J1939）を選ぶ
2. CAN ID とデータを 16 進数で入力する
3. **送信** をクリックする
4. 結果を確認する。UDS では、応答とその内容も表示される

### ログ解析 — 保存したログを見る

![ログ解析タブ。番号は下の手順に対応](docs/images/gui-analyze.png)

1. ログファイルを選ぶ
2. **解析開始** をクリックする

---

## コマンドリファレンス

### `vehicle-diag devices` — CAN 機器の一覧

つながっている CAN 機器を探し、`--interface` / `--channel` / `--serial` に指定する値を表示します。CAN には接続しません。オプションはありません。

調べるのは Vector、PEAK（`pcan`）、Kvaser、SocketCAN（Linux）です。ドライバがない機器は表示されません。1 つも見つからない場合の終了コードは `1` です。

---

### `vehicle-diag analyze` — オフラインログ解析

CANログファイルを読み込み、UDS/J1939 デコード・統計・レポートを出力します。

```
vehicle-diag analyze [OPTIONS] INPUT_FILE
```

**対応フォーマット:** `.log`（candump）/ `.asc`（Vector ASC）/ `.blf`（BLF）/ `.csv`

`.log` は、`candump -l` または `candump -L` で記録した形式です。CAN FD・リモートフレームなど読めない行は飛ばし、行数と最初の行を警告として表示します。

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
| `--interface TEXT` | CAN インターフェース（`pcan` / `kvaser` / `vector` / `socketcan` / `udp_multicast` / `virtual`） |
| `--channel TEXT` | チャンネル（例: `0`, `PCAN_USBBUS1`） |
| `--bitrate INTEGER` | ビットレート [bps] |
| `--app-name TEXT` / `--serial INTEGER` | [Vector の機器](#vector-の機器を使う場合)の選択 |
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
| `.asc` | Vector ASC | `analyze` / `replay` / GUI のログ解析で読める。CANalyzer / CANoe とも互換。迷ったらこれ |
| `.log` | candump | `analyze` / `replay` / GUI のログ解析で読める。送信・受信の区別は残らない |
| `.jsonl` | JSON Lines | 自作のプログラムで処理する場合用。`analyze` / `replay` では読めない |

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
| `--app-name TEXT` / `--serial INTEGER` | — | [Vector の機器](#vector-の機器を使う場合)の選択 |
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
| `--app-name TEXT` / `--serial INTEGER` | [Vector の機器](#vector-の機器を使う場合)の選択 |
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
| `--app-name TEXT` / `--serial INTEGER` | — | [Vector の機器](#vector-の機器を使う場合)の選択 |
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

終了コードは `diag` と同じです（`0` = 肯定応答、`1` = エラー・応答なし、`2` = 否定応答）。`3E 80` のように応答抑制を指定した場合は、応答がなくても `0` です。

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
| `--app-name TEXT` / `--serial INTEGER` | — | [Vector の機器](#vector-の機器を使う場合)の選択 |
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
| `--app-name TEXT` / `--serial INTEGER` | [Vector の機器](#vector-の機器を使う場合)の選択 |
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
| `--app-name TEXT` / `--serial INTEGER` | — | [CAN] [Vector の機器](#vector-の機器を使う場合)の選択 |
| `--config PATH` | — | 設定ファイル（YAML）。接続先の指定に使う |
| `--did-file PATH` | — | [DID 定義ファイル](#読み出した値を換算する)（YAML） |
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
| `session` | 0x10 DiagnosticSessionControl | `session extended`（または `session 03`） |
| `reset` | 0x11 ECUReset | `reset hard` / `key-off-on` / `soft` |
| `clear-dtc` | 0x14 ClearDiagnosticInformation | `clear-dtc --group FFFFFF` |
| `read-dtc` | 0x19 ReadDTCInformation (0x02 / 0x0A) | `read-dtc --subfn 02 --mask FF` |
| `rdbi` | 0x22 ReadDataByIdentifier | `rdbi F190`、`rdbi F190 F18C`（複数を順に読む） |
| `wdbi` | 0x2E WriteDataByIdentifier | `wdbi F190 --data 4E4557` |
| `routine` | 0x31 RoutineControl | `routine start 0201`（または `routine 01 0201`） |
| `tester-present` | 0x3E TesterPresent | `tester-present --suppress` |
| `batch` | 任意（CSV で指定） | `batch requests.csv` |

```bash
# PEAK PCAN-USB で接続した ECU の VIN を読む
vehicle-diag diag --interface pcan --channel PCAN_USBBUS1 --id 18DADAF9 rdbi F190

# 接続先を設定ファイルから読む
vehicle-diag diag --config vehicle-diag.yaml --id 7E0 session extended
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

名前で指定できる値は、`session` が `default` / `programming` / `extended`、`routine` が `start` / `stop` / `result` です。

`rdbi` に複数の DID を指定すると、1 つずつ順に読みます。読めない DID があっても残りを読み、終了コードはエラーがあれば `1`、否定応答だけなら `2` になります。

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

**出力 CSV:** `line`（入力の行番号）、`request_hex`、`status`、`response_hex`、`nrc`、`message`（否定応答・エラーの内容、または読み出した値の文字表示・換算結果）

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

`vehicle-diag live` / `replay` / `send` / `diag` / `simulate` の各コマンドは、YAML 設定ファイルに対応しています（GUI は未対応。代わりに前回の入力を覚えます）。`simulate` で使うのは CAN のバス接続だけです。

```bash
# サンプルをコピーして使う
cp examples/vehicle-diag.yaml vehicle-diag.yaml
```

```yaml
# バス接続
interface: virtual   # pcan / kvaser / vector / socketcan など
channel: 0
bitrate: 500000
# serial: 12345       # vector の場合だけ。app_name も指定できる

# 診断の接続先（diag 用）。ip (DoIP) か id (CAN) のどちらか一方
diag:
  ip: 192.168.0.10
  port: 13400
  source_address: 0x0E00
  target_address: 0x1000
  # id: 0x7E0          # CAN の場合。response_id は多くの場合省略可
  timeout: 2.0         # 応答を待つ時間 [秒]
  # did_file: dids.yaml  # DID 定義ファイル（この設定ファイルからの相対パス）

# デコード設定（live / send uds で使用）
decode:
  uds: true
  j1939: true

# フィルタ（live コマンド用）
filters:
  direction: null    # null / RX / TX
  ids: []            # 例: [18DADAF9, 18DAF9DA]
  pgns: []           # 例: [FECA, F004]

# 送信メッセージ定義（send list 用）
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

項目名や値を書き間違えると、その場所を示して終了します。

詳細なコメント付きサンプルは [`examples/vehicle-diag.yaml`](examples/vehicle-diag.yaml) を参照してください。

---

## 開発

```bash
pip install -e ".[dev]"

ruff check src tests   # lint
mypy                   # 型チェック（strict）
pytest                 # テスト（GUI を除きカバレッジ 100% 必須）
```

GUI のテスト（`tests/test_gui.py`）は、`pip install -e ".[dev,gui]"` で PySide6 を入れた場合だけ実行されます。画面のない環境でも動きます。

画面を変更したときは、`python docs/capture_gui.py` で README の画像を撮り直してください（日本語フォントが必要）。

CI でも同じ内容を Python 3.11 / 3.12 で実行し、GUI のテストは別のジョブで実行します。設計とコーディングのルールは [CLAUDE.md](CLAUDE.md) にまとめています。

---

## ライセンス

[MIT](LICENSE)
