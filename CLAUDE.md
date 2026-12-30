# CLAUDE.md

車載ネットワークの解析・診断ツール（CAN / J1939 / UDS / DoIP）。CLI と PySide6 GUI を提供する。

## コマンド

```bash
pip install -e ".[dev]"
ruff check src tests && mypy && pytest   # CI と同じ。カバレッジ 100% 必須（gui/ は対象外）
pip install -e ".[dev,gui]" && pytest tests/test_gui.py --no-cov   # GUI を変更したとき
python docs/capture_gui.py   # 画面を変更したとき、README の画像を撮り直す
```

実機なしの動作確認:

```bash
vehicle-diag simulate                        # ターミナル 1: DoIP の疑似 ECU
vehicle-diag diag --ip 127.0.0.1 rdbi F190   # ターミナル 2
vehicle-diag analyze examples/sample.asc     # CAN ログ解析
```

## 構成 (`src/vehicle_diag/`)

| 場所 | 役割 |
|------|------|
| `cli.py` | CAN 系コマンド（analyze / live / replay / send / gui） |
| `cli_diag.py` | `diag` / `simulate` コマンド |
| `hints.py` | エラーに添える「確認:」の文面。CLI と GUI で共用 |
| `yaml_input.py` | YAML の読み込みと書き間違いの確認。設定ファイルと DID 定義ファイルで共用 |
| `devices.py` | つながっている CAN 機器の検索。CLI と GUI で共用 |
| `cli_common.py` | CAN を使うコマンドに共通のオプション |
| `uds/definitions.py` | SID・NRC・サブファンクション・最小長の定義。**他のモジュールで重複定義しない** |
| `uds/services.py` | サービスごとのリクエスト生成と応答の解釈 |
| `uds/service.py` | `DiagnosticService`。送受信の手順（NRC 0x78 の待機、応答の対応付け） |
| `uds/batch.py` | CSV 一括実行（読み込み、確認、実行、結果の文面と保存）。CLI と GUI で共用 |
| `uds/did.py` | DID の値の文字表示と換算（DID 定義ファイル） |
| `uds/log.py` | 送受信ログ（JSON Lines） |
| `transport/` | 通信方式の共通インターフェース `Transport` と DoIP / CAN の実装 |
| `simulator.py` | 疑似 ECU（`SimulatedEcu`）と、それを DoIP / CAN で公開するクラス |
| `sender.py` / `isotp.py` / `addressing.py` | CAN の送受信、ISO-TP、応答 CAN ID の導出 |
| `decoder/` `reader/` `report/` `pipeline.py` `trace.py` `stats.py` | ログ解析 |
| `shared_bus.py` | 1 つの CAN 接続を受信表示・送信・診断で共有する |
| `gui/` | PySide6 GUI。通信は `gui/worker.py` の `TaskRunner` で別スレッドに出す |

## ルール

- 診断のロジックは `DiagnosticService` に置き、CLI / GUI には表示だけを書く。
- UDS のバイト列は `udsoncan`、DoIP のフレームは `doipclient` に任せる（シミュレータの DoIP 部分は検証相手なので独立に実装）。ISO-TP は `sender.py` をシミュレータも共用しているため、変更時は `can-isotp` など別の実装とも通信させて確認する。
- 通信方式を増やすときは `Transport` を実装する。`DiagnosticService` は変更しない。
- `Transport` の失敗は OSError 系、不正な引数・応答は ValueError で通知する。
- CAN の受信は `SharedBus.pump()` だけが行う。GUI の各機能は `tap()` で得た Bus を使い、元の Bus から直接 recv しない（フレームを奪い合うため）。
- 複数フレームの組み立てが必要な表示には `TraceBuilder` を 1 つ使い続ける（1 フレームごとに `build_trace_rows` を呼ぶと組み立てられない）。
- 読めない入力や知らない設定項目を黙って無視しない。警告かエラーで知らせる。
- 診断結果の文面は `ServiceResult.describe()` に置き、CLI と GUI で共用する。
- CLI の終了コード: 0=成功、1=エラー、2=ECU の否定応答。

### UDS サービスを追加する手順

1. `uds/services.py` に `*_request()` と `parse_*()` を追加
2. `uds/service.py` の `DiagnosticService` にメソッドを追加
3. `cli_diag.py` にサブコマンドを追加
4. `simulator.py` の `SimulatedEcu` に応答を追加
5. `tests/` の対応する 4 ファイルにテストを追加し、README のコマンド表を更新

## 間違えやすい仕様

- リクエスト SID には 0x83〜0x87 もある。応答かどうかはビット 6 (0x40) で判定する。
- DiagnosticSessionControl の応答は P2 が 1ms 単位、**P2\* が 10ms 単位**。
- サブファンクションのビット 7 (0x80) は応答抑制。抑制されるのは肯定応答だけ。0x2A の先頭バイトは対象外。
- 同じ SID を続けて送ると、前の要求の遅延応答が届くことがある。`expected_echo()` で DID などまで照合する。
- 29-bit 診断 ID は `18DA<宛先><送信元>`（物理）と `18DB<宛先><送信元>`（機能）。
- 11-bit 診断 ID は `7E0`〜`7E7` の応答が +8、`7DF` が機能アドレス。診断では `7FF` 以下の ID を 11-bit とみなす。
- 機能アドレスで要求しても、Flow Control は応答した ECU の物理アドレスへ送る。
- python-can の `virtual` は同じプロセス内でしか通信できない。プロセス間の確認には `udp_multicast` を使う。
- J1939 は PF < 0xF0 なら PGN の下位 8 ビットが宛先、0xF0 以上ならブロードキャスト。

## 経緯

can-diag を改名し、uds-client（DoIP 診断・GUI・シミュレータ）と uds-diag-tool-sub（CSV 一括実行・入力チェック）を統合したもの。旧リポジトリは開発を終了している。
