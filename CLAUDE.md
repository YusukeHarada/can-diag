# CLAUDE.md

車載ネットワークの解析・診断ツール（CAN / J1939 / UDS / DoIP）。CLI と PySide6 GUI を提供する。

## コマンド

```bash
pip install -e ".[dev]"
ruff check src tests && mypy && pytest   # CI と同じ。カバレッジ 100% 必須（gui/ は対象外）
pip install -e ".[dev,gui]" && pytest tests/test_gui.py --no-cov   # GUI を変更したとき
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
| `cli_common.py` | CAN を使うコマンドに共通のオプション |
| `uds/definitions.py` | SID・NRC・サブファンクション・最小長の定義。**他のモジュールで重複定義しない** |
| `uds/services.py` | サービスごとのリクエスト生成と応答の解釈 |
| `uds/service.py` | `DiagnosticService`。送受信の手順（NRC 0x78 の待機、応答の対応付け） |
| `uds/batch.py` | CSV 一括実行（読み込み、確認、実行） |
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

## 統合の進捗

uds-client と uds-diag-tool-sub を本リポジトリへ統合している。

| 段階 | 内容 | 状態 |
|------|------|------|
| 1 | UDS 応答処理の修正、SID / NRC 定義の集約 | 完了 |
| — | can-diag から vehicle-diag へ改名 | 完了 |
| 2 | DoIP・診断サービス・シミュレータの移行 | 完了 |
| 3 | 診断サービスを CAN (ISO-TP) でも使えるようにする | 完了 |
| 4 | CSV 一括実行と入力チェックの移行 | 完了 |
| 5 | GUI に診断タブを追加、送信タブの不具合修正 | 完了 |
| 6 | 旧リポジトリに移行先を記載してアーカイブ | 未着手 |
