// T4.5 — ParamSpec から DOM コントロールを生成し、変更を onChange に通知する。
// グループ単位で <fieldset> にまとめる。値の型に応じて入力要素を切り替え。

export function renderControls(container, paramSpecs, onChange) {
  container.innerHTML = "";
  const grouped = groupBy(
    paramSpecs.filter((p) => !p.hidden),
    (p) => p.group || "default"
  );

  for (const [groupName, items] of grouped) {
    const fieldset = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = groupName;
    fieldset.appendChild(legend);
    for (const spec of items) {
      fieldset.appendChild(buildParamRow(spec, onChange));
    }
    container.appendChild(fieldset);
  }
}

function buildParamRow(spec, onChange) {
  const row = document.createElement("div");
  row.className = "param-row";

  const labelLine = document.createElement("div");
  labelLine.className = "label-line";
  const label = document.createElement("span");
  label.textContent = spec.label || spec.name;
  labelLine.appendChild(label);
  if (spec.unit) {
    const unit = document.createElement("span");
    unit.textContent = `[${spec.unit}]`;
    unit.style.color = "#8a8a92";
    labelLine.appendChild(unit);
  }
  row.appendChild(labelLine);

  switch (spec.type) {
    case "float":
    case "int":
      row.appendChild(buildNumericPair(spec, onChange));
      break;
    case "bool":
      row.appendChild(buildCheckbox(spec, onChange));
      break;
    case "enum":
      row.appendChild(buildEnumSelect(spec, onChange));
      break;
    default:
      row.appendChild(buildTextInput(spec, onChange));
  }
  return row;
}

function buildNumericPair(spec, onChange) {
  const wrap = document.createElement("div");
  wrap.style.display = "grid";
  wrap.style.gridTemplateColumns = "1fr auto";
  wrap.style.gap = "8px";
  wrap.style.alignItems = "center";

  const range = document.createElement("input");
  range.type = "range";
  if (spec.min !== null && spec.min !== undefined) range.min = spec.min;
  if (spec.max !== null && spec.max !== undefined) range.max = spec.max;
  if (spec.step !== null && spec.step !== undefined) range.step = spec.step;
  range.value = spec.value;

  const num = document.createElement("input");
  num.type = "number";
  if (spec.min !== null && spec.min !== undefined) num.min = spec.min;
  if (spec.max !== null && spec.max !== undefined) num.max = spec.max;
  if (spec.step !== null && spec.step !== undefined) num.step = spec.step;
  num.value = spec.value;

  const isInt = spec.type === "int";
  const cast = (s) => (isInt ? parseInt(s, 10) : parseFloat(s));

  const sync = (src, final) => (e) => {
    const v = cast(e.target.value);
    if (Number.isNaN(v)) return;
    if (src === range) num.value = v;
    else range.value = v;
    onChange(spec.name, v, { final });
  };
  // input = ドラッグ中、change = マウスアップ等の確定。
  range.addEventListener("input", sync(range, false));
  range.addEventListener("change", sync(range, true));
  num.addEventListener("input", sync(num, false));
  num.addEventListener("change", sync(num, true));
  wrap.appendChild(range);
  wrap.appendChild(num);
  return wrap;
}

function buildCheckbox(spec, onChange) {
  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.checked = !!spec.value;
  // checkbox は離散値なので change を最終確定として扱う
  cb.addEventListener("change", (e) =>
    onChange(spec.name, e.target.checked, { final: true })
  );
  return cb;
}

function buildEnumSelect(spec, onChange) {
  const sel = document.createElement("select");
  for (const c of spec.choices || []) {
    const opt = document.createElement("option");
    opt.value = c;
    opt.textContent = c;
    if (c === spec.value) opt.selected = true;
    sel.appendChild(opt);
  }
  sel.addEventListener("change", (e) =>
    onChange(spec.name, e.target.value, { final: true })
  );
  return sel;
}

function buildTextInput(spec, onChange) {
  const inp = document.createElement("input");
  inp.type = "text";
  inp.value = String(spec.value ?? "");
  inp.addEventListener("input", (e) =>
    onChange(spec.name, e.target.value, { final: false })
  );
  inp.addEventListener("change", (e) =>
    onChange(spec.name, e.target.value, { final: true })
  );
  return inp;
}

function groupBy(items, keyFn) {
  const map = new Map();
  for (const item of items) {
    const k = keyFn(item);
    if (!map.has(k)) map.set(k, []);
    map.get(k).push(item);
  }
  return map;
}
