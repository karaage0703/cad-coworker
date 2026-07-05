// T4.6 + iPad 対応 — three-cad-viewer (bernhard-42) を CDN から import し、
// 'cad-mesh' CustomEvent を受けて scene を再描画する。
// 加えて、コンテナサイズ変化に追従する（ResizeObserver で再 init + 最後の mesh を再描画）。

import { Viewer, Display } from "https://esm.sh/three-cad-viewer@4.3.8";

const container = document.getElementById("viewer");
container.style.position = "relative";

const renderOptions = {
  ambientIntensity: 1.0,
  directIntensity: 1.1,
  metalness: 0.3,
  roughness: 0.65,
  edgeColor: 0x707070,
  defaultOpacity: 0.5,
};

const viewerOptions = {
  ortho: true,
  control: "trackball",
  up: "Z",
  collapse: 1,
};

let display;
let viewer;
let lastMesh = null;
let lastSize = { w: 0, h: 0 };
let resizeTimer = null;

function fitOrientationMarker() {
  const marker = viewer?.rendered?.orientationMarker;
  if (!marker) return;
  const size = container.clientWidth < 500 ? 112 : 128;
  if (marker.width === size && marker.height === size) return;
  marker.width = size;
  marker.height = size;
  if (marker.camera) {
    marker.camera.left = -size;
    marker.camera.right = size;
    marker.camera.top = size;
    marker.camera.bottom = -size;
    marker.camera.updateProjectionMatrix?.();
  }
}

function buildOptions() {
  return {
    cadWidth: Math.max(200, container.clientWidth),
    height: Math.max(200, container.clientHeight),
    treeWidth: 0,
    theme: "dark",
    pinning: false,
    measureTools: false,
    explodeTool: false,
    zebraTool: false,
  };
}

function recreateViewer() {
  // リサイズで作り直す前にカメラ状態を保存しておく（あれば復元）。
  const snap = captureCamera();
  // 既存 viewer / Display は dispose API が無いので DOM を一掃して作り直す。
  container.innerHTML = "";
  const opts = buildOptions();
  display = new Display(container, opts);
  viewer = new Viewer(display, opts, () => {});
  window.viewer = viewer; // デバッグ用
  lastSize = { w: container.clientWidth, h: container.clientHeight };
  if (lastMesh) {
    viewer.render(structuredClone(lastMesh), renderOptions, viewerOptions);
    fitOrientationMarker();
    if (snap) restoreCamera(snap);
  }
}

function scheduleResize() {
  if (resizeTimer !== null) clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    resizeTimer = null;
    const w = container.clientWidth;
    const h = container.clientHeight;
    // 大きく変わった時だけ作り直し（10px 未満の揺らぎは無視）
    if (Math.abs(w - lastSize.w) < 10 && Math.abs(h - lastSize.h) < 10) return;
    recreateViewer();
  }, 200);
}

function captureCamera() {
  if (!viewer) return null;
  try {
    // position / quaternion / target / zoom を一括で保持する。
    // 向き(quaternion)だけ復元すると、再 render で render() が ISO プリセット
    // 位置にカメラを置き直したあと向きだけ上書きされ、カメラ位置と向きが
    // 食い違って物体が画面外へ飛ぶ（特に一度ビューを回したあと）。位置と
    // ターゲットも含めて丸ごと復元すれば、パラメータ微調整では同じ視点が保たれる。
    return viewer.getCameraLocationSettings?.() ?? null;
  } catch {
    return null;
  }
}

function restoreCamera(snap) {
  if (!snap || !viewer) return;
  try {
    if (viewer.setCameraLocationSettings) {
      viewer.setCameraLocationSettings(
        snap.position ?? null,
        snap.quaternion ?? null,
        snap.target ?? null,
        snap.zoom ?? null
      );
    }
  } catch {
    // 失敗しても view は壊れない（リセットされるだけ）
  }
}

window.addEventListener("cad-mesh", (e) => {
  lastMesh = e.detail;
  if (!viewer) {
    recreateViewer();
    return;
  }
  // パラメータ変更で再 render する場合、render 前のカメラ状態を保存して
  // 直後に復元する（そうしないと毎回ビュー方向がリセットされる）。
  const snap = captureCamera();
  // three-cad-viewer は `if (!this.bbox)` で bounding box を初回だけ計算して
  // キャッシュし、再 render では再計算しない。形状サイズ／中心が変わっても
  // カメラのターゲット（= 旧 bbox 中心）が更新されず、モデルが画面外へ
  // ドリフトする。再描画のたびに bbox を破棄して再計算させ、新しい形状の
  // 中心にターゲットを合わせ直す。
  viewer.bbox = null;
  viewer.render(structuredClone(lastMesh), renderOptions, viewerOptions);
  fitOrientationMarker();
  if (snap) restoreCamera(snap);
});

window.addEventListener("resize", scheduleResize);
window.addEventListener("orientationchange", scheduleResize);
new ResizeObserver(scheduleResize).observe(container);
