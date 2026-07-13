# cad-coworker 使い方

## インストール

要件:

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- C/C++ compiler / CMake / SWIG（`nlopt==2.6.2` のビルドに使用）

```bash
git clone https://github.com/karaage0703/cad-coworker.git
cd cad-coworker

./scripts/setup.sh
```

macOSでは事前に `xcode-select --install`（未導入時のみ）と `brew install cmake swig`、DGX Spark / Ubuntuでは `sudo apt-get install -y build-essential cmake swig` を実行する。セットアップスクリプトはCMake 4との互換設定を適用し、最後にCadQueryとnloptのimportを確認する。

詳細・トラブルシュートは [README.md](../README.md) の「セットアップ（開発者向け）」を参照。

## クイックスタート

```bash
uv run cad-coworker --port 8765 --host 0.0.0.0
```

ブラウザで http://localhost:8765/ を開く。

Windowsでは `run.bat` を使用できる。Python 3.12で環境を同期し、サーバーのヘルスチェック成功後に設定したhost/portのブラウザを開く。

```powershell
run.bat --host 0.0.0.0 --port 8765
run.bat --scripts "C:\CAD Models"
```

- 上部の `select` で `simple_box` を選ぶ
- 左ペインのスライダーを動かすと右ペインの 3D モデルが追従
- 右上の `STL保存` ボタンで現在のパラメータの STL をダウンロード

CLI オプション:

| オプション | 既定 | 説明 |
|------|----|------|
| `--host` | `127.0.0.1` | 待ち受けホスト。LAN/Tailscale 経由で使うなら `0.0.0.0` |
| `--port` | `8765` | 待ち受けポート |
| `--scripts` | リポジトリ同梱の `examples/` | スクリプトを置くディレクトリ |
| `--reload` | off | uvicorn の auto reload（開発用） |
| `--dev` | off | DEBUG ログ + WS エラーに traceback 同梱 |
| `--open-browser` | off | `/api/health` 応答後にブラウザを開く（`run.bat` が使用） |

## 自分のスクリプトを置く

`--scripts` で指定したディレクトリ直下の `.py` が一覧に出る。スクリプトは
`cadquery.cqgi` で実行可能であること、トップレベルに `show_object(result)` を
含むこと、が条件。

例:

```python
import cadquery as cq

WIDTH = 100.0  # 幅 [mm] @min=20 @max=200 @step=0.5 @group=サイズ
HEIGHT = 30.0  # 高さ [mm] @min=5 @max=100 @step=0.5 @group=サイズ

result = cq.Workplane("XY").box(WIDTH, WIDTH, HEIGHT)
show_object(result)
```

### コメント拡張構文（ディレクティブ）

`# ラベル [unit] @key=value @key2=value2 ...` の形式でコメントを書くと、
パーサが `ParamSpec` を構築する際にメタデータとして取り込む。

| ディレクティブ | 値 | 効果 |
|----|----|----|
| `@min=N`     | float | スライダー下限 |
| `@max=N`     | float | スライダー上限 |
| `@step=N`    | float | スライダーの刻み |
| `@group=名前` | string | UI でグループ化（`<fieldset>`）。日本語可 |
| `@label=名前` | string | コメント前半のラベルを上書き |
| `@unit=mm`   | string | 単位を上書き（コメント `[mm]` 自動抽出より優先） |
| `@type=int / float / bool / str / enum` | string | 型を強制 |
| `@choices=a,b,c` | string | enum の選択肢 |
| `@hidden`    | flag | UI に出さない |

省略時は値の型から推定（int / float / bool / str）し、min/max は値の ±50%、
step は値域の 1/100（int の場合は最低 1）で補填される。

### 制約・既知の挙動

- CQGI は `X = -2.0` のような unary minus を伴う代入を拾わない。
  負数を扱いたいときは `OFFSET = 0.0  # @min=-10 @max=10` のように 0 起点で書いて、
  ディレクティブで負の min を指定すると良い。
- 不明な `@xxx` は警告ログを出して `raw_directives` に保持される（前方互換）。

## 機能一覧

| 機能 | 概要 |
|------|------|
| パラメータ自動展開 | CQGI でトップレベル代入を解析 → スライダー / 数値入力に変換 |
| リアルタイムプレビュー | スライダー操作 150ms 後に粗いビルド → マウスアップで高品質ビルド |
| メッシュキャッシュ | 同一 (script, params, quality) は 64 件 LRU でキャッシュ |
| stale ジョブ破棄 | 操作中に新しい値が来たら未着手ジョブを捨てる |
| ビュー方向保持 | パラメータ変更による再描画でカメラ位置・向きをキープ |
| STL 保存 | バイナリ STL を生成し 5 分間有効な署名 URL を発行 |
| エラー UI | パース / ビルド / タイムアウト時にプレビュー上に赤バナー |
| iPad 縦 / 狭画面対応 | 900px 未満で controls / viewer を 2 段配置 |

## トラブルシュート

### `uv sync` で CadQuery / nlopt の解決に失敗する

CadQuery / OCP / nlopt は、OS・CPU・Python バージョンごとの wheel 提供状況に影響を受けやすい。
本リポジトリでは `pyproject.toml` の uv 設定で GitHub 版 CadQuery、`cadquery-ocp 7.9.x`、`nlopt==2.6.2`、NumPy `>=1.26,<2` を組み合わせている。

直接 `uv sync` を実行せず、まず `./scripts/setup.sh` を使う。macOSのCMake 4で `Compatibility with CMake < 3.5 has been removed` と表示される場合に必要な互換設定をスクリプトが適用する。DGX Sparkでも同じスクリプトを使用できる。

別環境で失敗する場合は次を確認する。

- `uv --version`
- `python --version`
- `uv sync -v` のエラー本文
- `pyproject.toml` の `[tool.uv.sources]` / `[tool.uv]`

### Bambu Studio で開いた STL の寸法がスライダーと違う

CadQuery の単位は mm。Bambu Studio 側の単位が mm に設定されているか確認。

### iPad で `*.ts.net` のホスト名が解決できない

iPad の Tailscale 設定で MagicDNS が ON になっているか確認。OFF だと IPv4
アドレス（例: `100.86.210.85`）でアクセスする必要がある。

### ビルドが時々 `BuildTimeoutError` で落ちる

設定上 30 秒で打ち切る。スレッドは中断不可なため、その間 CPU は走り続ける
（次のジョブ受け付けは継続）。重いスクリプトは tessellation を粗くする
（`@group` を絞ってパラメータを少なくする）か、`worker.DEFAULT_BUILD_TIMEOUT_SEC`
を引き上げる。

## FAQ

**Q. 既存の STL/STEP を読み込んで微修正できる？**
A. MVP 範囲外。CadQuery スクリプト経由のパラメトリック設計のみ。

**Q. STEP / 3MF の出力は？**
A. MVP は STL のみ。`exporter.py` のディスパッチを増やせば追加可能。

**Q. 自分の Mac から DGX Spark 上の cad-coworker を使いたい**
A. `--host 0.0.0.0` で起動 → Tailscale で接続 →
   `http://<spark>.tail*.ts.net:8765/` で OK。
