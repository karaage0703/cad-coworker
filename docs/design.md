# cad-coworker 設計書

## 概要

CadQuery でパラメトリック設計した 3D モデルを、ブラウザ GUI からスライダー / 数値入力でリアルタイムに微修正できるツール。

### 解く問題

CadQuery で 3D モデルを設計するとき、寸法を少し変えるたびに「コード編集 → スクリプト実行 → STL 確認」のループが発生する。「もう少し大きく」「あと 0.5mm 広げて」みたいな微調整はインタラクティブに触れた方が圧倒的に速い。

### ユーザー

- 当面のターゲット: 自分（からあげ）一人
- 3D プリンタで部品を作る人、ロボットフレーム / ケース / マウントを設計する人
- CadQuery スクリプトを書ける（または書ける AI を持っている）人
- ブラウザ操作で十分な人

### 価値

- **微調整が秒で終わる**: スライダーで寸法を動かすと即プレビュー、決めたら STL 保存
- **既存スクリプトをそのまま使える**: `WIDTH = 100.0  # 幅 [mm]` 形式の既存資産をそのまま読み込める
- **ローカル完結 / Tailscale 経由**: クラウドに上げない、PC でもスマホでも触れる

### 印刷ターゲット（参考）

- 主な印刷機: **Bambu Lab A1 mini**（造形サイズ 180×180×180mm）
- 主スライサ: Bambu Studio
- 出力 STL は造形範囲を超えるサイズも生成可能（cad-coworker 側で制限はかけない）

---

## 要件

### ユーザーストーリー

#### US-1: スクリプトを読み込む
ブラウザでスクリプトを選んで開く → パラメータ調整を始められる。
- WHEN ユーザーがブラウザで `/` を開く THE 利用可能なスクリプト一覧を表示する
- WHEN ユーザーが一覧からスクリプトを選択する THE そのスクリプトのパラメータ一覧と初期 3D プレビューを表示する
- IF スクリプトが CQGI で解析できない THEN わかりやすいエラーを画面に表示する

#### US-2: パラメータをいじる
スライダー / 数値入力でパラメータを変える → 直感的に微修正。
- WHEN ユーザーがスライダーを操作する THE プレビューが debounce 後に更新される（操作中は粗い品質、停止後に高品質）
- WHEN ユーザーが数値入力に直接値を入れる THE プレビューが更新される
- THE 各パラメータには名前・現在値・min / max / step が表示される
- WHEN パラメータがグループ指定されている THE グループ別にまとめて表示される
- WHEN ユーザーが手動で min / max を超える値を入れた THE 入力時点で警告を出すが、ビルドは試みる

#### US-3: パラメータ UI のメタデータを定義する
スクリプト中のコメントで UI の挙動を制御する。

**コメント拡張の構文（将来含む確定版）:**

| 記法 | 例 | 用途 | フェーズ |
|------|----|------|---------|
| `@min=値` | `@min=10` | スライダー下限 | MVP |
| `@max=値` | `@max=200` | スライダー上限 | MVP |
| `@step=値` | `@step=0.5` | スライダー刻み | MVP |
| `@group=名前` | `@group=本体` | UI グループ分け | MVP |
| `@label=表示名` | `@label=幅` | UI 表示ラベル（省略時は変数名） | MVP |
| `@unit=単位` | `@unit=mm` | UI に表示する単位 | MVP |
| `@type=型` | `@type=bool` `@type=enum` `@type=int` | 型ヒント | Phase 2 |
| `@choices=A,B,C` | `@choices=red,blue,green` | enum の選択肢 | Phase 2 |
| `@hidden` | `@hidden` | UI に出さない（内部定数） | Phase 2 |

- 形式: `WIDTH = 100.0  # 幅 [mm] @min=50 @max=200 @step=0.5 @group=本体`
- MVP では数値型（int / float）と上記 MVP マークの記法のみ実装
- パーサは Phase 2 の記法も読み飛ばさず保持する（前方互換）
- 不明な `@xxx` は warning を出して無視する
- 省略時のデフォルト: 数値範囲は現在値の ±50%、step は値域の 1/100、group は "default"

#### US-4: プレビューを見る
- THE プレビューはマウス（タッチ）で回転・パン・ズーム可能
- THE プレビュー更新時に視点（カメラ位置）はリセットされない
- WHEN プレビュー更新中 THE 「ビルド中」インジケータを画面に出す
- IF ビルドが 30 秒以上かかる THE タイムアウトしてエラーを出す

#### US-5: STL を保存する
- WHEN ユーザーが「STL 保存」を押す THE 現在のパラメータで STL を生成し、ブラウザでダウンロード可能にする
- THE STL はバイナリ形式で出力する
- THE ファイル名は `{script}_{YYYYMMDD_HHMMSS}.stl`
- THE 出力 STL は Bambu Studio で開ける形式である
- **Phase 2:** STEP / 3MF / OBJ などの他形式エクスポート

### 非機能要件

| 区分 | 要件 |
|------|------|
| 体感速度 | スライダー粗更新 1 秒以内、高品質 3 秒以内、キャッシュヒット 300ms 以内 |
| 動作環境 | Linux (Ubuntu/Debian, x86_64 / ARM64), Python 3.12+, WebGL 2.0 対応ブラウザ |
| ネットワーク | ローカル LAN / Tailscale 内のみ。インターネット公開しない |
| 安全性 | 任意 Python コード実行を明示。明示パス指定のみ実行。認証なし（信頼ネット前提） |
| 開発体験 | `uv run cad-coworker` 1 コマンドで起動、フロントはビルド工程なし |

### スコープ外（MVP）

- 複数モデル同時表示・差分比較
- パラメータプリセット保存・呼び出し
- 履歴 / undo / redo
- マルチユーザー、認証、共有
- スクリプトのブラウザ内編集（外部エディタ前提）
- パラメータ変更を script ファイルに書き戻す機能
- 印刷機固有のチェック（造形範囲超過、サポート要否、オーバーハング判定など）はスライサ側に任せる
- マルチカラー / マルチマテリアル対応の出力

---

## 技術スタック

### 言語・ランタイム

- **Python 3.12+** (バックエンド)
- **HTML / CSS / 純 JS (ESM)** (フロントエンド)
- パッケージ管理: `uv` (Python)、フロントはビルドツールなし

### バックエンド

| 用途 | ライブラリ | 理由 |
|------|-----------|------|
| Web フレームワーク | FastAPI | WebSocket 対応 |
| ASGI サーバー | uvicorn[standard] | FastAPI 標準 |
| 3D モデリング | CadQuery (cadquery, cadquery-ocp) | パラメトリック設計の中核 |
| パラメータ抽出 | CadQuery CQGI (`cadquery.cqgi`) | 公式機能でトップレベル代入を解析 |
| メッシュ生成 | OCP (Open Cascade) tessellation | CadQuery 経由 |

### フロントエンド

| 用途 | ライブラリ | 理由 |
|------|-----------|------|
| 3D ビューア | three-cad-viewer | CadQuery メッシュ向けに最適化 |
| 内部 3D エンジン | three.js | three-cad-viewer の依存 |
| UI | 素の HTML + CSS + JS (ESM) | シンプル優先 |
| 通信 | WebSocket (FastAPI 経由) | リアルタイム更新 |
| ライブラリ取得 | CDN (unpkg) | Tailscale 経由でオンライン前提 |

### 通信プロトコル

- **WebSocket**: パラメータ変更通知、プレビュー更新（mesh データ転送）
- **HTTP REST**: スクリプト一覧取得、STL 保存

---

## アーキテクチャ

```
┌────────────────────────────────────────────────────────────────────┐
│                          ブラウザ                                    │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐     │
│  │ controls.js  │→ │   app.js     │→ │  viewer.js (three-   │     │
│  │ (パラメUI)   │  │ (状態 / WS)  │  │  cad-viewer)         │     │
│  └──────────────┘  └──────┬───────┘  └──────────────────────┘     │
└──────────────────────────┼──────────────────────────────────────────┘
                           │ WebSocket /ws/build
                           │ HTTP /api/scripts, /api/export
                           ▼
┌────────────────────────────────────────────────────────────────────┐
│                       FastAPI (uvicorn)                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐     │
│  │   api.py     │  │  parser.py   │  │     cache.py         │     │
│  │  (routing)   │  │  (CQGI解析)  │  │  (mesh LRU)          │     │
│  └──────┬───────┘  └──────────────┘  └──────────────────────┘     │
│         │ asyncio.Queue                                             │
│         ▼                                                           │
│  ┌────────────────────────────────────────────────────────────┐    │
│  │          worker.py  (常駐 CadQuery ワーカー)                │    │
│  │  - CQGI build_with_options(params)                          │    │
│  │  - OCP tessellation                                         │    │
│  │  - exporter.py (STL 出力)                                   │    │
│  └────────────────────────────────────────────────────────────┘    │
└────────────────────────────────────────────────────────────────────┘
```

### データフロー

```
[1. ユーザーがスクリプト選択]
  → frontend: GET /api/scripts → backend: スクリプト一覧
  → ユーザーが選択 → frontend: GET /api/scripts/<id>/params
  → backend: parser.py で CQGI 解析 → パラメータ JSON 返却
  → frontend: controls.js が UI 生成、初期 mesh 取得

[2. パラメータ変更]
  → frontend: スライダー操作 → debounce 150ms
  → WebSocket で {script_id, params, quality} 送信
  → backend: worker.py でビルド → mesh 生成
  → cache.py でキャッシュ → WebSocket で mesh 返送
  → frontend: viewer.js で表示更新

[3. STL 保存]
  → frontend: 「保存」ボタン → POST /api/export
  → backend: exporter.py で生成 → token 返却
  → frontend: GET /api/download/{token} でダウンロード
```

### 体感最適化

| 手法 | 概要 |
|------|------|
| Trailing debounce | スライダー操作中は 150ms 待ってから再ビルド |
| 2 段品質 | ドラッグ中は粗い tessellation、停止後に高品質 |
| Stale job 破棄 | 新しいリクエストが来たら古いジョブを破棄 |
| Mesh cache | `script_hash + param_hash + quality` でメッシュをキャッシュ（LRU 64） |
| 常駐ワーカー | Python プロセス再起動を避けて起動オーバーヘッド削減 |
| Mesh 直送 | プレビュー時は STL を作らず tessellated mesh を直接送信 |

---

## ディレクトリ構成

```
cad-coworker/
├── pyproject.toml             uv 管理、cad-coworker パッケージ定義
├── README.md
├── docs/
│   ├── design.md              本ファイル（公開設計書）
│   └── usage.md               使い方
├── src/
│   └── cad_coworker/
│       ├── __init__.py
│       ├── __main__.py        `python -m cad_coworker` エントリ
│       ├── server.py          uvicorn 起動 / FastAPI app
│       ├── api.py             REST + WebSocket
│       ├── parser.py          CQGI + コメント拡張パーサ
│       ├── worker.py          常駐ビルドワーカー
│       ├── cache.py           mesh LRU キャッシュ
│       ├── exporter.py        STL 出力
│       ├── models.py          Pydantic モデル
│       └── frontend/          静的配信
│           ├── index.html
│           ├── style.css
│           ├── app.js
│           ├── viewer.js
│           └── controls.js
├── examples/
│   ├── simple_box.py
│   └── enclosure.py
└── tests/
    ├── test_parser.py
    ├── test_cache.py
    └── test_worker.py
```

### モジュール責務

#### backend

| モジュール | 責務 |
|-----------|------|
| `server.py` | FastAPI アプリ初期化、起動、静的ファイル配信 |
| `api.py` | エンドポイント定義（スクリプト一覧 / WebSocket / 保存） |
| `parser.py` | CQGI でスクリプト解析、コメント拡張からメタデータ抽出 |
| `worker.py` | 常駐 Python タスクとして CadQuery ビルドを実行、tessellation を返す |
| `cache.py` | `script_hash + param_hash + quality` キーのメッシュキャッシュ |
| `exporter.py` | 確定パラメータで STL をファイル出力 |
| `models.py` | Pydantic スキーマ集約 |

#### frontend

| モジュール | 責務 |
|-----------|------|
| `index.html` | ページレイアウト |
| `app.js` | WebSocket 接続、状態管理、debounce 処理 |
| `viewer.js` | three-cad-viewer 初期化、mesh 更新 |
| `controls.js` | パラメータ仕様からスライダー / 数値入力を生成 |

### コーディング規約

- Python: ruff + mypy（pyproject.toml で設定）
- JS: 素の ES Modules、Prettier 整形
- 命名: snake_case (Python) / camelCase (JS)
- パス参照: 絶対パスをハードコードしない、`pathlib.Path` ベース

### テスト方針

- **ユニット**: parser のメタデータ抽出、cache の hit/miss、exporter の出力
- **統合**: worker のビルドフロー、API のエンドツーエンド
- **手動**: ブラウザでスライダー操作 → プレビュー更新 → STL を Bambu Studio で開く
- フロント側の自動テストは MVP では省略

---

## データモデル

### ParamSpec
```python
class ParamSpec(BaseModel):
    name: str
    label: str
    type: Literal["float", "int", "bool", "enum", "str"]
    value: float | int | bool | str
    min: float | None = None
    max: float | None = None
    step: float | None = None
    unit: str | None = None
    group: str = "default"
    choices: list[str] | None = None
    hidden: bool = False
    raw_directives: dict[str, str]
```

### ScriptInfo
```python
class ScriptInfo(BaseModel):
    id: str
    name: str
    path: str
    error: str | None = None
```

### WS メッセージ
```python
class BuildRequest(BaseModel):
    type: Literal["build"] = "build"
    request_id: str
    script_id: str
    params: dict[str, float | int | bool | str]
    quality: Literal["draft", "high"] = "draft"

class BuildAccepted(BaseModel):
    type: Literal["accepted"] = "accepted"
    request_id: str

class BuildResult(BaseModel):
    type: Literal["result"] = "result"
    request_id: str
    mesh: MeshData
    elapsed_ms: int
    cache_hit: bool

class BuildError(BaseModel):
    type: Literal["error"] = "error"
    request_id: str
    message: str
    traceback: str | None = None  # dev mode のみ

class BuildCancelled(BaseModel):
    type: Literal["cancelled"] = "cancelled"
    request_id: str
```

### MeshData
```python
class MeshData(BaseModel):
    vertices: list[float]      # [x0,y0,z0, x1,y1,z1, ...]
    indices: list[int]
    normals: list[float]
    bbox: dict[str, list[float]]
```

---

## API 仕様

### REST

| メソッド | パス | 用途 |
|---------|------|------|
| `GET`  | `/api/scripts`                    | スクリプト一覧取得 |
| `GET`  | `/api/scripts/{script_id}/params` | パラメータ仕様取得 |
| `POST` | `/api/export`                     | STL 生成 |
| `GET`  | `/api/download/{token}`           | 生成 STL ダウンロード（5分 TTL） |
| `GET`  | `/api/health`                     | ヘルスチェック |
| `GET`  | `/`                               | フロントエンド `index.html` |

#### POST /api/export
```json
// request
{ "script_id": "simple_box", "params": {"WIDTH": 100.0, ...}, "format": "stl" }

// response (200)
{ "filename": "simple_box_20260502_153000.stl", "size": 12345, "download_url": "/api/download/<token>" }
```

### WebSocket: `/ws/build`

```
client → server: BuildRequest
server → client: BuildAccepted (即時)
server → client: BuildResult or BuildError or BuildCancelled
```

**stale job ルール:**
- 同じ WS で新しい BuildRequest が来たら、未処理キュー上の古い request は `BuildCancelled` で破棄
- 実行中ジョブは中断しない（OCC は中断しにくい）が、結果到着時にキャッシュは更新する

---

## 主要な技術判断（決定ログ）

| 判断 | 採用 | 棄却案 | 理由 |
|------|------|--------|------|
| パラメータ抽出 | CQGI | 自前 AST 解析 | 公式実装、メンテ不要、エッジケースが少ない |
| 3D ビューア | three-cad-viewer | three.js を直接 / Babylon | CadQuery メッシュ向けの ergonomics が既製品 |
| プレビュー転送 | mesh 直送 | STL 経由 | tessellation だけでよく、ASCII/STL の余分な変換不要 |
| Worker 構造 | 常駐 + Queue(maxsize=1) | 都度プロセス起動 | 起動コスト排除、stale 破棄が単純 |
| WS / REST 分離 | WS = build / REST = static | 全部 REST | プレビューの双方向通知に WS が向く |
| パッケージレイアウト | src layout | flat layout | uv editable install / テスト時の import が安定 |
| フロント | 素 ESM + CDN | React / Vue + bundler | MVP 規模で過剰、ビルド工程なしで開発が速い |
| 認証 | なし | basic auth | LAN/Tailscale 前提で割り切る、必要なら Phase 2 |
| ハング時の worker | 諦めて次のジョブを受ける | subprocess 化 + kill | MVP 単純化、将来改善 |

---

## リスクと対策

| リスク | 影響 | 対策 |
|--------|------|------|
| three-cad-viewer の API が想定と違う | UI 表示できない | 着手初期に PoC で確認 |
| OCP の tessellation がスレッドセーフでない | クラッシュ | 単一ワーカー直列実行で回避 |
| ハングするスクリプト（無限ループ） | UI フリーズ | タイムアウト 30 秒で打ち切り |
| メッシュサイズが巨大（数十 MB） | WS 転送遅延 | 圧縮、quality=draft で頂点数を制限 |
| examples が薄い | 動作確認不足 | A1 mini で実際にプリント可能なサンプルを 2 本用意 |

---

## オープン項目（実装中に決める）

- three-cad-viewer の正確な API・最新版バージョン
- tessellation tolerance の draft / high の具体値（実測で調整）
- WS の `permessage-deflate` 設定可否（uvicorn の設定確認）
- ダウンロード token の TTL 詳細（5 分？10 分？）
