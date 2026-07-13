# cad-coworker

CadQuery でパラメトリック設計した 3D モデルを、ブラウザ GUI からスライダー / 数値入力でリアルタイムに微修正できるツール。

![cad-coworker screenshot](docs/images/cover.png)

## なにをするツール？

- 既存の CadQuery スクリプト（`WIDTH = 100.0  # 幅 [mm]` 形式でパラメータが定義された Python ファイル）を読み込む
- スクリプトのパラメータをスライダー / 数値入力 UI に自動で展開
- パラメータ変更 → 即時 3D プレビュー更新
- 確定したパラメータで STL / STEP を保存

## 技術スタック

| レイヤ | 採用 |
|--------|------|
| バックエンド | FastAPI + WebSocket |
| 実行層 | 常駐 Python ワーカー |
| パラメータ抽出 | CadQuery CQGI |
| UI メタデータ | スクリプトのコメント拡張（`@min @max @step @group`） |
| 3D ビューア | three-cad-viewer |
| プレビュー転送 | tessellated mesh 直送（STL は保存時のみ生成） |
| 体感最適化 | trailing debounce / 2 段品質 / stale job 破棄 / mesh cache |

## ドキュメント

- 設計: [`docs/design.md`](docs/design.md)
- 使い方: [`docs/usage.md`](docs/usage.md)（インストール / CLI / コメント拡張構文 / トラブルシュート / FAQ）
- スキル: [`SKILL.md`](SKILL.md)（AI エージェント向け。設計 → cad-coworker で微調整 → STL 出力 / 上書き保存のワークフローと設計の注意点）

## クイックスタート

セットアップ後、以下で起動。

```bash
uv run cad-coworker --port 8765 --host 0.0.0.0
```

ブラウザで http://localhost:8765/ を開くと `examples/simple_box.py` が読み込まれる。`--scripts <dir>` で自分のスクリプトディレクトリを指定可能。

詳しくは [`docs/usage.md`](docs/usage.md) 参照。

## AI agent workspace の skill として使う

Codex / Claude / xangi などの agent workspace で使う場合は、workspace の `skills/` にこのリポジトリを clone します。

- Codex: `~/.codex/skills/` または repo の `.agents/skills/`
- Claude Code: `~/.claude/skills/` または repo の `.claude/skills/`
- xangi: workspace の `skills/`

```bash
cd /path/to/agent-skills
git clone https://github.com/karaage0703/cad-coworker.git cad-coworker
```

clone 後、使っている agent の手順に従ってスキル一覧を再読み込みし、`cad-coworker` が見えることを確認します。
その後は agent に CAD スクリプト作成、GUI 起動、STL/STEP 出力まで任せられます。

```text
cad-coworker スキルを使って、この workspace の cad-scripts にモデルを作って。cad-coworker を起動して、ブラウザで調整できるところまで確認して。
```

agent に任せる内容の目安:

- `cad-scripts/` に CadQuery スクリプトを作る
- パラメータを `WIDTH = 100.0  # 幅 [mm] @min=...` 形式で定義する
- `uv sync` で依存関係をセットアップする
- `cad-coworker --scripts <cad-scripts>` を起動する
- `/api/health` と対象スクリプトのパラメータ取得を確認する
- ローカルまたはリモート環境からブラウザで開ける URL を案内する
- 必要に応じて STL / STEP を出力する

## セットアップ（開発者向け）

要件: Python 3.12+ / [uv](https://docs.astral.sh/uv/)

`nlopt==2.6.2` をソースからビルドするため、C/C++ compiler / CMake / SWIG が必要になる。

macOS:

```bash
xcode-select --install  # 未導入の場合のみ
brew install cmake swig
./scripts/setup.sh
```

DGX Spark / Ubuntu (ARM64):

```bash
sudo apt-get update
sudo apt-get install -y build-essential cmake swig
./scripts/setup.sh
```

Windows:

```powershell
uv sync --python 3.12
```

Windows では `nlopt>=2.9` の wheel をそのまま使うため、C/C++ compiler / CMake / SWIG は不要。`run.bat` をダブルクリック（またはコマンドラインで実行）すると、初回の `uv sync` からサーバー起動・ブラウザ表示までまとめて行える。`cadquery-ocp` の wheel は Python 3.12/3.13 のみ提供のため、uv がより新しい Python を選んでしまう場合は `uv python pin 3.12` を実行する。

セットアップスクリプトはOSにかかわらず `uv sync` を実行し、CadQueryとnloptをimportできるところまで確認する。追加の `uv sync` オプションもそのまま渡せる。

```bash
./scripts/setup.sh --no-dev
```

確認:

```bash
uv run python -c "import cadquery as cq; print(cq.__version__)"
```

### CadQuery / nlopt の依存について

- CadQuery / OCP / nlopt は、OS・CPU・Python バージョンごとの wheel 提供状況に影響を受けやすい。
- `pyproject.toml` では uv 向けに `cadquery` を GitHub 版へ向け、`cadquery-ocp 7.9.x` と組み合わせている。
- ARM64 Linux では新しい `nlopt` wheel が無いことがあるため、`nlopt==2.6.2` に固定し、uv の `no-build-isolation-package` でソースビルドできるようにしている。
- 逆に Windows では `nlopt 2.6.2` の wheel が古い Python（3.8 以前）向けしか無く import に失敗するため、プラットフォームマーカーで Windows のみ `nlopt>=2.9` を使う。
- macOSのCMake 4では `nlopt 2.6.2` の古いCMake宣言が拒否されるため、`scripts/setup.sh` が `CMAKE_POLICY_VERSION_MINIMUM=3.5` を設定する。この設定はDGX Spark上のビルドにも適用できる。
- `nlopt 2.6.2` は NumPy 2.x ABI では import に失敗するため、NumPy は `>=1.26,<2` に固定している。

別環境で解決に失敗する場合は、`pyproject.toml` の `[tool.uv.sources]` / `[tool.uv]` を確認し、CadQuery と nlopt の対応バージョンを調整する。

## ライセンス

[MIT License](LICENSE)
