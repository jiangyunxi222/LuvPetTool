"use strict";

const $ = id => document.getElementById(id);
const drafts = new Map();
const dirty = new Set();
let project, config, selected, kind = "motion", busy = false;

const motionFields = [
  ["Name", "name", "事件名"], ["File", "file", "动作文件"], ["Sound", "sound", "语音文件"],
  ["Expression", "expression", "关联表情", "expression"],
  ["Language", "language", "语言"], ["Priority", "priority", "优先级", "integer"],
  ["Weight", "weight", "组内比重", "integer", 1, 999],
  ["MotionDuration", "motion_duration", "事件时长（毫秒）", "integer"],
  ["FadeIn", "fade_in", "淡入（毫秒）", "integer"], ["FadeOut", "fade_out", "淡出（毫秒）", "integer"],
  ["Speed", null, "播放倍速", "decimal"], ["PreMtn", "pre_mtn", "前置事件"], ["NextMtn", "next_mtn", "后续事件"],
  ["Text", "text", "字幕", "wide"], ["Command", "command", "开始指令", "wide"],
  ["PostCommand", "post_command", "结束指令", "wide"],
  ["FileLoop", "file_loop", "循环动作", "flag"], ["Interruptable", "interruptable", "同级可打断", "flag"],
];
const spineAudioFields = [
  [null, "sound_channel", "语音声道", "integer"], [null, "sound_volume", "语音音量", "decimal"],
  [null, "sound_delay", "语音延迟（毫秒）", "integer"], [null, "sound_loop", "语音循环", "flag"],
  [null, "text_delay", "字幕延迟（毫秒）", "integer"], [null, "text_duration", "字幕时长（毫秒）", "integer"],
];
const spineMixFields = [
  [null, "blend_mode", "混合模式", "blend"], [null, "blend_weight", "混合权重", "decimal"],
  [null, "fade_in_loop", "同动画淡入（毫秒）", "integer"],
];
const spineIntimacyFields = [
  [null, "intimacy.min", "最低好感度", "signed"],
  [null, "intimacy.max", "最高好感度", "signed"],
  [null, "intimacy.equal", "指定好感度", "signed"],
  [null, "intimacy.bonus", "好感度奖励", "signed"],
];
const motionDateFields = [
  ["TimeLimit.Month", "time_limit.month", "触发月份", "signed", 1, 12],
  ["TimeLimit.Day", "time_limit.day", "触发日期", "signed", 1, 31],
  ["TimeLimit.Hour", "time_limit.hour", "触发小时", "signed", 0, 23],
  ["TimeLimit.Minute", "time_limit.minute", "触发分钟", "signed", 0, 59],
  ["TimeLimit.Sustain", "time_limit.sustain", "时段长度（分钟）", "signed", 0, 2147483647],
  ["TimeLimit.Birthday", "time_limit.birthday", "仅在生日触发", "flag"],
  ["Ignorable", "ignorable", "排在有效限时动作后时跳过", "flag"],
];
const hitFields = [
  ["Name", "name", "区域名"], ["Id", "id", "网格 ID"], ["Motion", "motion", "点击事件"],
  ["Order", "order", "命中顺序", "integer"], ["IgnoreVisibility", "ignore_visibility", "透明时可触发", "flag"],
];
const spineHitFields = [
  [null, "name", "区域名"], [null, "id", "骨骼 ID"],
  [null, "width", "宽度", "decimal"], [null, "height", "高度", "decimal"],
  [null, "center_x", "中心 X", "decimal"], [null, "center_y", "中心 Y", "decimal"],
  ["Order", "order", "命中顺序", "integer"], [null, "enabled", "启用区域", "flag"],
  [null, "motion", "点击事件"], [null, "down_mtn", "按下事件"], [null, "up_mtn", "松开事件"],
  [null, "enter_mtn", "进入事件"], [null, "exit_mtn", "离开事件"],
];

function status(message, error = false) {
  $("status").textContent = message;
  $("status").dataset.error = String(error);
}

async function execute(job) {
  if (busy) return;
  busy = true;
  const before = document.querySelectorAll("button:not(:disabled), select:not(:disabled)");
  before.forEach(element => { element.disabled = true; });
  try { await job(); }
  catch (error) { status(error.message.replace(/^Error invoking remote method '[^']+': Error: /, ""), true); }
  finally {
    before.forEach(element => { element.disabled = false; });
    $("inspect").disabled = !project;
    $("remove").disabled = !selected || selected.index === -1;
    busy = false;
  }
}

function lists() {
  const modern = Boolean(config.FileReferences);
  const refs = modern ? config.FileReferences : config;
  const motionKey = modern ? "Motions" : "motions";
  const areaKey = modern ? "HitAreas" : "hit_areas";
  return { modern, refs, motionKey, areaKey, motions: refs[motionKey] ?? Object.create(null), areas: config[areaKey] ?? [] };
}

function renderList() {
  const list = $("items");
  list.replaceChildren();
  if (!config) return;
  const { motions, areas, modern } = lists();
  const entries = kind === "motion" ? Object.entries(motions).flatMap(([group, rows]) =>
    Array.isArray(rows) ? rows.map((row, index) => ({ group, row, index })) : []) : areas.map((row, index) => ({ row, index }));
  const query = $("search").value.trim().toLowerCase();
  for (const entry of entries) {
    if (!entry.row || typeof entry.row !== "object") continue;
    const name = entry.row[modern ? "Name" : "name"] || entry.row[modern ? "Id" : "id"];
    const label = kind === "motion" ? [entry.group, name || `第 ${entry.index + 1} 项`].join(" · ") : name || "未命名区域";
    if (!label.toLowerCase().includes(query)) continue;
    const row = document.createElement("li"), button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.title = label;
    if (selected?.row === entry.row) button.setAttribute("aria-current", "true");
    button.addEventListener("click", () => { selected = entry; renderList(); renderForm(); });
    row.append(button);
    list.append(row);
  }
}

function renderEventRows(fields, {id, title, entries, rowFields, addText, limit}) {
  const section = document.createElement("fieldset");
  section.id = id;
  section.className = "spine-event-fields";
  const legend = document.createElement("legend");
  legend.textContent = title;
  const list = document.createElement("div");
  const add = document.createElement("button");
  add.type = "button";
  add.textContent = addText;
  function append(choice, index) {
    const row = document.createElement("div");
    row.className = "choice-row";
    row.dataset.index = index;
    for (const [key, title, value, hint] of rowFields(choice)) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.dataset.choiceField = key;
      input.value = value ?? "";
      input.dataset.original = input.value;
      if (hint) input.placeholder = hint;
      label.append(title, input);
      row.append(label);
    }
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "移除";
    remove.onclick = () => { row.remove(); add.disabled = list.children.length >= limit; };
    row.append(remove);
    list.append(row);
    add.disabled = list.children.length >= limit;
    return row.querySelector("input");
  }
  if (Array.isArray(entries)) entries.forEach(append);
  add.onclick = () => append(null, -1).focus();
  section.append(legend, list, add);
  fields.append(section);
}

const variableFields = modern => modern ? ["VarFloats", "Name", "Code", "Type"] : ["var_floats", "name", "code", "type"];

function renderForm() {
  const fields = $("fields");
  fields.replaceChildren();
  $("detail-empty").hidden = Boolean(selected);
  $("form-actions").hidden = !selected;
  $("remove").disabled = !selected || selected.index < 0;
  renderEventOrder();
  if (!selected) return;
  const { modern, refs } = lists();
  const spine = config.type === 9;
  const plan = kind === "motion" ? [["group", "group", "动作组"], ...motionFields] : spine ? spineHitFields : hitFields;
  if (kind === "motion") plan.push(...motionDateFields);
  if (kind === "motion" && spine) plan.push(...spineMixFields, ...spineAudioFields, ...spineIntimacyFields, [null, "enabled", "初始启用", "flag"]);
  for (const [native, legacy, title, type, min, max] of plan) {
    const usesSorting = spine && legacy === "order" && Object.hasOwn(selected.row, "sorting");
    const key = usesSorting ? "sorting" : modern ? native : legacy;
    if (!key || (spine && type === "expression")) continue;
    const label = document.createElement("label");
    const input = document.createElement(type === "blend" || type === "expression" ? "select" : type === "wide" ? "textarea" : "input");
    input.name = key;
    let value = key === "group" ? selected.group : selected.row[key];
    if (key.includes(".")) {
      const [block, property] = key.split(".");
      value = selected.row[block]?.[property];
      if (/^time_limit\.|^TimeLimit\./.test(key) && Number(value) === -1) value = undefined;
    }
    if (modern && (key === "FadeIn" || key === "FadeOut")) {
      const seconds = selected.row[key + "Time"];
      if (Number.isFinite(seconds)) value = Math.round(seconds * 1000);
    }
    if (type === "blend") {
      input.append(new Option("默认覆盖", ""), new Option("覆盖", "0"), new Option("叠加", "1"));
      input.value = value ?? "";
      input.dataset.original = input.value;
    } else if (type === "expression") {
      const entries = refs[modern ? "Expressions" : "expressions"];
      const names = new Set();
      if (Array.isArray(entries)) {
        for (const entry of entries) {
          const name = entry?.[modern ? "Name" : "name"];
          if (typeof name === "string" && name) names.add(name);
        }
      }
      if (typeof value === "string" && value) names.add(value);
      input.append(new Option("无", ""));
      for (const name of names) input.append(new Option(name, name));
      input.value = value ?? "";
      input.dataset.original = input.value;
    } else if (type === "flag") {
      input.type = "checkbox";
      if (key === "enabled") value ??= true;
      if (key === "FileLoop" || key === "file_loop") value = value || Number(selected.row[modern ? "WrapMode" : "wrap_mode"]) === 1;
      input.checked = [true, 1, "1", "true"].includes(value);
      input.dataset.original = String(input.checked);
      label.className = "flag";
    } else {
      if (type === "integer" || type === "decimal" || type === "signed") {
        input.type = "number";
        input.step = type === "decimal" ? "any" : "1";
        if (native !== "Order" && !key.startsWith("center_")) input.min = native === "Speed" ? ".01" : native === "Priority" ? "2" : "0";
        if (native === "Priority") input.max = "9";
        if (key === "sound_channel") input.max = "2";
        if (key === "sound_volume" || key === "blend_weight") input.max = "1";
        if (native === "Order") { input.min = "-2147483647"; input.max = "2147483647"; }
        if (type === "signed") { input.min = "-2147483648"; input.max = "2147483647"; }
        if (min !== undefined) input.min = min;
        if (max !== undefined) input.max = max;
      }
      if (type === "wide") { input.rows = 2; label.className = "wide"; }
      input.value = value ?? "";
      input.dataset.original = input.value;
    }
    if (key === "group" || kind === "hit" && (key === "Name" || key === "Id" || key === "name" || key === "id")) input.required = true;
    const caption = spine && key === "file" ? "动画名称" : title;
    label.append(input.type === "checkbox" ? input : caption, input.type === "checkbox" ? caption : input);
    fields.append(label);
  }
  if (spine && kind === "motion") {
    renderEventRows(fields, {
      id: "spine-choices", title: "对话选项", addText: "添加选项", limit: 32, entries: selected.row.choices,
      rowFields: choice => [["text", "选项文字", choice?.text],
        ["target", "动作组或组名:事件名", choice?.next_mtn || [choice?.group, choice?.motion].filter(Boolean).join(":")]],
    });
  }
  if (kind === "motion") {
    const [entries, name, code] = variableFields(modern);
    renderEventRows(fields, {
      id: spine ? "spine-variables" : "cubism-variables", title: "浮点变量", addText: "添加规则", limit: 128,
      entries: selected.row[entries], rowFields: rule => [
        ["name", spine ? "变量名或 @动画名" : "变量名或 @参数名", rule?.[name]],
        ["code", "条件或操作", rule?.[code], "equal 0 或 assign 1"],
      ],
    });
  }
}

function renderEventOrder() {
  const isSavedEvent = kind === "motion" && selected?.index >= 0;
  $("event-order").hidden = !isSavedEvent;
  if (!isSavedEvent) return;
  const rows = lists().motions[selected.group];
  $("event-earlier").disabled = selected.index === 0;
  $("event-later").disabled = selected.index >= rows.length - 1;
}

function moveSelectedEvent(direction) {
  const index = selected.index;
  const rows = lists().motions[selected.group];
  const nextIndex = index + direction;
  if (nextIndex < 0 || nextIndex >= rows.length) return;
  [rows[index], rows[nextIndex]] = [rows[nextIndex], rows[index]];
  selected.index = nextIndex;
  dirty.add($("model").value);
  renderList();
  renderEventOrder();
  status("已调整动作组内顺序。");
}

function removeSelected(motions, areas) {
  if (selected.index < 0) return;
  if (kind === "hit") areas.splice(selected.index, 1);
  else {
    const rows = motions[selected.group];
    rows.splice(selected.index, 1);
    if (!rows.length) delete motions[selected.group];
  }
}

function used() {
  dirty.add($("model").value);
  status("改动已应用到当前底包草稿。");
  renderList();
  renderForm();
}

$("detail").addEventListener("submit", event => {
  event.preventDefault();
  if (!selected) return;
  const { modern, refs, motionKey, areaKey, motions, areas } = lists();
  const row = { ...selected.row };
  const form = $("detail");
  const group = form.elements.namedItem("group")?.value.trim();
  if (kind === "motion" && !group) return status("请填写动作组。", true);
  for (const input of $("fields").querySelectorAll("input, textarea, select")) {
    const key = input.name;
    if (!key || key === "group") continue;
    const value = input.type === "checkbox" ? String(input.checked) : input.value;
    if (value === input.dataset.original) continue;
    if (key.includes(".")) {
      const [block, property] = key.split(".");
      row[block] = {...row[block]};
      if (value === "") delete row[block][property];
      else row[block][property] = input.type === "checkbox" ? input.checked : Number(value);
      if (!Object.keys(row[block]).length) delete row[block];
      continue;
    }
    if (value === "") delete row[key];
    else row[key] = input.type === "checkbox" ? input.checked : input.type === "number" || key === "blend_mode" ? Number(value) : value;
    if (config.type === 9 && key === "sorting") delete row.order;
    if (key === "FileLoop" || key === "file_loop") delete row[modern ? "WrapMode" : "wrap_mode"];
    if (modern && (key === "FadeIn" || key === "FadeOut")) delete row[key + "Time"];
  }
  if ($("spine-choices")) {
    const previous = Array.isArray(row.choices) ? row.choices : [];
    const choices = [];
    for (const option of $("spine-choices").querySelectorAll(".choice-row")) {
      const index = Number(option.dataset.index);
      const text = option.querySelector('[data-choice-field="text"]');
      const target = option.querySelector('[data-choice-field="target"]');
      if (index >= 0 && text.value === text.dataset.original && target.value === target.dataset.original) {
        choices.push(previous[index]);
        continue;
      }
      if (!text.value.trim() || !target.value.trim()) return status("请填写选项文字和对应动作。", true);
      const choice = {...previous[index], text: text.value.trim()};
      if (index < 0 || target.value !== target.dataset.original) {
        choice.next_mtn = target.value.trim();
        delete choice.group;
        delete choice.motion;
      }
      choices.push(choice);
    }
    if (choices.length) row.choices = choices;
    else if (previous.length) delete row.choices;
  }
  const variableEditor = $("cubism-variables") ?? $("spine-variables");
  if (variableEditor) {
    const spine = config.type === 9;
    const [entries, nameKey, codeKey, typeKey] = variableFields(modern);
    const conditionType = modern ? 1 : 0;
    const previous = Array.isArray(row[entries]) ? row[entries] : [];
    const variables = [];
    for (const item of variableEditor.querySelectorAll(".choice-row")) {
      const index = Number(item.dataset.index);
      const name = item.querySelector('[data-choice-field="name"]');
      const code = item.querySelector('[data-choice-field="code"]');
      if (index >= 0 && name.value === name.dataset.original && code.value === code.dataset.original) {
        variables.push(previous[index]);
        continue;
      }
      const rule = /^(greater(?:_equal)?|lower(?:_equal)?|equal|not_equal|assign|add|subtract|substract|multiply|divide|init|round)\s+(\S+)$/.exec(code.value.trim());
      if (!name.value.trim() || !rule) return status("请填写变量名、有效操作与操作值。", true);
      const entry = {...previous[index], [nameKey]: name.value.trim(), [codeKey]: `${rule[1]} ${rule[2]}`};
      if (!spine) {
        const comparison = /^(?:greater|lower|equal|not_equal)/.test(rule[1]);
        entry[typeKey] = comparison ? conditionType : 2;
      }
      variables.push(entry);
    }
    if (variables.length) row[entries] = variables;
    else if (previous.length) delete row[entries];
  }
  if (kind === "hit" && ![row[modern ? "Name" : "name"], row[modern ? "Id" : "id"]].every(value => value?.trim())) {
    return status(config.type === 9 ? "请填写区域名和骨骼 ID。" : "请填写区域名和网格 ID。", true);
  }
  let index = selected.index;
  if (kind === "hit") {
    if (index < 0) index = areas.length;
    areas[index] = row;
    config[areaKey] = areas;
  } else if (index >= 0 && group === selected.group) motions[group][index] = row;
  else {
    removeSelected(motions, areas);
    if (!Object.hasOwn(motions, group)) Object.defineProperty(motions, group, { value: [], enumerable: true, configurable: true });
    index = motions[group].push(row) - 1;
  }
  if (kind === "motion") refs[motionKey] = motions;
  selected = { row, index, group };
  used();
});

function slotColorHex(value) {
  const rgb = Number.isFinite(value) ? Math.trunc(value) & 0xffffff : 0xffffff;
  return "#" + rgb.toString(16).padStart(6, "0");
}

function slotColorValue(input, previous) {
  return Number.isFinite(previous) && slotColorHex(previous) === input.value
    ? previous : Number.parseInt(input.value.slice(1), 16);
}

function addSlotSettingsItem(kind, slotIds, item = {}, index = -1) {
  const opacity = kind === "opacity";
  const card = $("slot-color-item").content.firstElementChild.cloneNode(true);
  card.dataset.index = index;
  const field = name => card.querySelector(`[name="${name}"]`);
  card.querySelector("legend").textContent = item.name || (opacity ? "新透明度项" : "新颜色项");
  field("presetName").value = item.name ?? "";
  field("presetText").value = item.text ?? "";
  field("presetHidden").checked = ![null, undefined, false, 0, "0", "false"].includes(item.hidden);
  if (opacity) {
    card.querySelector("[data-initial-color]").remove();
    card.querySelector("[data-initial-opacity]").hidden = false;
    const input = field("initialOpacity");
    input.disabled = false;
    input.value = Number.isFinite(item.value) ? String(item.value * 100) : index < 0 ? "100" : "";
    card.querySelector(".slot-color-palette").remove();
    card.querySelector("[data-remove-preset]").textContent = "移除透明度项";
  } else {
    card.querySelector("[data-initial-opacity]").remove();
    field("initialColor").value = slotColorHex(item.value);
    fillSlotPalette(card, item, field("initialColor"));
  }
  const ids = Array.isArray(item.ids) ? item.ids : [];
  const idsField = field("slotIds");
  idsField.value = ids.join("\n");
  const picker = card.querySelector("[data-slot-picker]");
  picker.hidden = !slotIds.length;
  if (slotIds.length) {
    const select = picker.querySelector("select");
    select.append(...slotIds.map(id => new Option(id, id)));
    select.addEventListener("change", () => {
      const id = select.value;
      if (id && !idsField.value.split(/\r?\n/).includes(id)) {
        idsField.value = idsField.value ? idsField.value.trimEnd() + "\n" + id : id;
      }
      select.value = "";
    });
  }
  card.querySelector("[data-remove-preset]").onclick = () => card.remove();
  $(`slot-${kind}-items`).append(card);
  return field("presetName");
}

function fillSlotPalette(card, item, initialColor) {
  const palette = card.querySelector("[data-palette]");
  function updatePaletteOrder() {
    for (const [index, row] of Array.from(palette.children).entries()) {
      row.querySelector("[data-earlier]").disabled = index === 0;
      row.querySelector("[data-later]").disabled = index === palette.children.length - 1;
    }
    card.querySelector("[data-palette-note]").hidden = !palette.children.length;
  }
  function addColor(choice, index) {
    const row = $("slot-color-choice").content.firstElementChild.cloneNode(true);
    row.dataset.index = index;
    row.querySelector('[name="colorName"]').value = choice?.key ?? "";
    const input = row.querySelector('[name="colorValue"]');
    input.value = slotColorHex(choice?.value);
    row.querySelector("[data-use-color]").onclick = () => { initialColor.value = input.value; };
    row.querySelector("[data-earlier]").onclick = () => {
      row.previousElementSibling?.before(row);
      updatePaletteOrder();
    };
    row.querySelector("[data-later]").onclick = () => {
      row.nextElementSibling?.after(row);
      updatePaletteOrder();
    };
    row.querySelector("[data-remove-color]").onclick = () => { row.remove(); updatePaletteOrder(); };
    palette.append(row);
    return row;
  }
  if (Array.isArray(item.key_values)) item.key_values.forEach(addColor);
  card.querySelector("[data-add-color]").onclick = () => {
    addColor(null, -1).querySelector('[name="colorName"]').focus();
    updatePaletteOrder();
  };
  updatePaletteOrder();
}

function renderSlotSettings(kind, slotIds) {
  $(`slot-${kind}-items`).replaceChildren();
  const settings = config?.controllers?.[`slot_${kind}`];
  $(`slot-${kind}-form`).elements.enabled.checked = Boolean(settings) && ![false, 0, "0", "false"].includes(settings.enabled);
  if (Array.isArray(settings?.items)) {
    settings.items.forEach((item, index) => {
      if (item && typeof item === "object") addSlotSettingsItem(kind, slotIds, item, index);
    });
  }
}

function useSlotSettings(kind, checked) {
  const opacity = kind === "opacity";
  const attribute = `slot_${kind}`;
  const settings = {...config.controllers?.[attribute]};
  const previousItems = Array.isArray(settings.items) ? settings.items : [];
  const items = [], names = new Set();
  for (const card of $(`slot-${kind}-items`).children) {
    const previous = previousItems[Number(card.dataset.index)] ?? {};
    const field = name => card.querySelector(`[name="${name}"]`);
    const name = field("presetName").value.trim();
    const idsField = field("slotIds");
    const originalIds = Array.isArray(previous.ids) ? previous.ids : [];
    const ids = idsField.value === originalIds.join("\n") ? originalIds
      : [...new Set(idsField.value.split(/\r?\n/).map(id => id.trim()).filter(Boolean))];
    if (!name || !ids.length) return status("每个设置项都需要名称和至少一个插槽 ID。", true);
    if (names.has(name)) return status("设置项的名称需要唯一。", true);
    names.add(name);
    const item = {...previous, name, ids};
    const label = field("presetText").value.trim();
    if (label || Object.hasOwn(previous, "text")) item.text = label;
    const hidden = field("presetHidden").checked;
    if (hidden || Object.hasOwn(previous, "hidden")) item.hidden = hidden;
    if (opacity) {
      const input = field("initialOpacity").valueAsNumber;
      if (Number.isFinite(input)) item.value = previous.value * 100 === input ? previous.value : input / 100;
      else delete item.value;
      items.push(item);
      continue;
    }
    item.value = slotColorValue(field("initialColor"), previous.value);
    const previousChoices = Array.isArray(previous.key_values) ? previous.key_values : [];
    const choices = Array.from(card.querySelector("[data-palette]").children, row => {
      const old = previousChoices[Number(row.dataset.index)] ?? {};
      const key = row.querySelector('[name="colorName"]').value.trim();
      const choice = {...old, value: slotColorValue(row.querySelector('[name="colorValue"]'), old.value)};
      if (key || Object.hasOwn(old, "key")) choice.key = key;
      return choice;
    });
    if (choices.length) item.key_values = choices;
    else if (previousChoices.length) delete item.key_values;
    items.push(item);
  }
  config.controllers ??= {};
  config.controllers[attribute] = {...settings, enabled: checked, items};
  renderSlotSettings(kind, drafts.get($("model").value).slotIds);
  used();
}

for (const kind of ["color", "opacity"]) {
  const form = $(`slot-${kind}-form`);
  $(`add-slot-${kind}`).addEventListener("click", () => {
    if (config?.type !== 9) return;
    if (!$(`slot-${kind}-items`).children.length) form.elements.enabled.checked = true;
    addSlotSettingsItem(kind, drafts.get($("model").value).slotIds).focus();
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (config?.type === 9) useSlotSettings(kind, form.elements.enabled.checked);
  });
}

const cubismForm = $("cubism-controller-form");
const cubismItems = $("cubism-controller-items");
const cubismKinds = {
  ParamValue: { legacy: "param_value", target: "参数 ID", keys: true },
  ParamLoop: { legacy: "param_loop", loop: true },
  ParamHit: { legacy: "param_hit", drag: true },
  ParamTrigger: { legacy: "param_trigger", trigger: true },
  AreaTrigger: { legacy: "area_trigger", areaTrigger: true },
  PartOpacity: { legacy: "part_opacity", target: "部件 ID", percent: true },
  ArtmeshOpacity: { legacy: "artmesh_opacity", target: "网格 ID", percent: true },
  ArtmeshColor: { legacy: "artmesh_color", target: "网格 ID", color: true },
};

function cubismSettings() {
  const controller = cubismForm.elements.controller.value;
  const kind = cubismKinds[controller];
  const locations = [config, config.Options, config.options].filter(Boolean);
  for (const location of locations) {
    for (const group of ["Controllers", "controllers"]) {
      const entries = location[group];
      if (!entries) continue;
      for (const key of [controller, kind.legacy]) {
        if (Object.hasOwn(entries, key)) {
          return { kind, location, group, key, entries, lower: key === kind.legacy };
        }
      }
    }
  }
  const lower = !config.FileReferences;
  const group = lower ? "controllers" : "Controllers";
  return { kind, location: config, group, key: lower ? kind.legacy : controller, entries: config[group], lower };
}

const cubismKey = (field, lower) => lower ? field.replace(/[A-Z]/g, (letter, index) => (index ? "_" : "") + letter.toLowerCase()) : field;
const cubismEnabled = value => ![false, 0, "0", "false"].includes(value);
function cubismField(record, key, lower) {
  return record?.[cubismKey(key, lower)] ?? record?.[cubismKey(key, !lower)];
}

function writeCubismField(record, property, lower, value) {
  const canonical = cubismKey(property, lower);
  const alternate = cubismKey(property, !lower);
  if (value === undefined) {
    delete record[canonical];
    delete record[alternate];
  } else {
    record[Object.hasOwn(record, alternate) && !Object.hasOwn(record, canonical) ? alternate : canonical] = value;
  }
}

const cubismLoopDefaults = { Type: 0, Duration: 1000, BlendMode: 0, Weight: 1, Enabled: true, TimeSync: false };
const cubismLoopFields = ["Name", "Type", "Duration", "MinValue", "MaxValue", "MinInterval", "MaxInterval",
  "BlendMode", "Weight", "Enabled", "TimeSync"];

const cubismDragDefaults = { Type: 0, Axis: 0, Factor: 0.01, Weight: 1, ReleaseType: 0,
  Enabled: true, LockParam: false, LowPriority: false };
const cubismDragFields = ["Name", "Id", "HitArea", "Type", "Axis", "Factor", "MinValue", "MaxValue", "Weight", "Release",
  "ReleaseType", "Enabled", "LockParam", "LowPriority", "BeginMtn", "EndMtn", "MinMtn", "MaxMtn"];
const cubismTriggerFields = ["Name", "Id"];
const cubismThresholdFields = ["Value", "Direction", "Motion"];
const cubismAreaTriggerFields = ["Name", "TargetArea", "EnterMtn", "ExitMtn"];

const cubismInput = (card, name) => card.querySelector(`[name="${name}"]`);

function fillCubismInputs(card, fields, defaults, item, lower) {
  for (const key of fields) {
    const input = cubismInput(card, key);
    const value = cubismField(item, key, lower) ?? defaults[key];
    if (input.type === "checkbox") {
      input.checked = cubismEnabled(value);
      input.dataset.original = String(input.checked);
    } else {
      if (input.tagName === "SELECT" && !Array.from(input.options).some(option => option.value === String(value))) {
        input.add(new Option(String(value), String(value)));
      }
      input.value = value ?? "";
      input.dataset.original = input.value;
    }
  }
}

function writeCubismInputs(card, fields, item, original, lower) {
  for (const key of fields) {
    const input = cubismInput(card, key);
    const raw = input.type === "checkbox" ? String(input.checked) : input.value;
    if (raw === input.dataset.original && (original || !input.required)) continue;
    let value = raw.trim();
    if (input.type === "checkbox") value = input.checked;
    if (value !== "" && (input.type === "number" || input.tagName === "SELECT")) value = Number(value);
    writeCubismField(item, key, lower, value === "" ? undefined : value);
  }
}

function appendCubismParameterCard(card, index, name) {
  card.dataset.index = index;
  if (name) card.querySelector("legend").textContent = name;
  card.querySelector("[data-earlier]").onclick = () => card.previousElementSibling?.before(card);
  card.querySelector("[data-later]").onclick = () => card.nextElementSibling?.after(card);
  card.querySelector("[data-remove-item]").onclick = () => card.remove();
  cubismItems.append(card);
  return cubismInput(card, "Name");
}

function addCubismLoopItem(lower, item, index) {
  const card = $("cubism-loop-item").content.firstElementChild.cloneNode(true);
  const field = name => cubismInput(card, name);
  const targets = cubismField(item, "Ids", lower) ?? cubismField(item, "Id", lower) ?? "";
  field("targets").value = Array.isArray(targets) ? targets.join("\n") : String(targets).replaceAll(",", "\n");
  field("targets").dataset.original = field("targets").value;
  fillCubismInputs(card, cubismLoopFields, cubismLoopDefaults, item, lower);
  const updateLoopFields = () => {
    const type = field("Type").value;
    const disabled = ["1", "2"].includes(type);
    field("MinInterval").disabled = disabled;
    field("MaxInterval").disabled = disabled;
    field("Duration").disabled = type === "2";
    field("TimeSync").disabled = disabled;
  };
  field("Type").addEventListener("change", updateLoopFields);
  updateLoopFields();
  return appendCubismParameterCard(card, index, cubismField(item, "Name", lower));
}

function readCubismLoopItem(card, original, lower) {
  const item = { ...original };
  const input = cubismInput(card, "targets");
  if (!original || input.value !== input.dataset.original) {
    const ids = [...new Set(input.value.split(/[\n,]/).map(id => id.trim()).filter(Boolean))];
    if (!ids.length) return null;
    if (ids.length > 1 || cubismField(original, "Ids", lower) !== undefined) {
      writeCubismField(item, "Ids", lower, ids);
      writeCubismField(item, "Id", lower, undefined);
    } else {
      writeCubismField(item, "Id", lower, ids[0]);
    }
  }
  writeCubismInputs(card, cubismLoopFields, item, original, lower);
  return item;
}

function addCubismTriggerItem(lower, item, index) {
  const card = $("cubism-trigger-item").content.firstElementChild.cloneNode(true);
  const nativeRows = cubismField(item, "Items", lower);
  const formerRows = cubismField(item, "TriggerValues", lower);
  const useFormerRows = nativeRows == null && Array.isArray(formerRows);
  card.dataset.thresholdKey = useFormerRows ? "TriggerValues" : "Items";
  fillCubismInputs(card, cubismTriggerFields, { Id: cubismField(item, "Parameter", lower) }, item, lower);
  const values = card.querySelector("[data-thresholds]");
  function addThreshold(data, previousIndex) {
    const row = $("cubism-trigger-threshold").content.firstElementChild.cloneNode(true);
    row.dataset.index = previousIndex;
    if (useFormerRows && previousIndex >= 0) {
      const direction = Number(cubismField(data, "Direction", lower) ?? 0);
      data = { ...data, [cubismKey("Direction", lower)]: [2, 0, 1][direction] ?? 2 };
    }
    fillCubismInputs(row, cubismThresholdFields, { Value: 0, Direction: 0 }, data, lower);
    row.querySelector("[data-remove-threshold]").onclick = () => row.remove();
    values.append(row);
    return cubismInput(row, "Value");
  }
  const thresholds = useFormerRows ? formerRows : nativeRows;
  if (Array.isArray(thresholds)) thresholds.forEach(addThreshold);
  card.querySelector("[data-add-threshold]").onclick = () => addThreshold({}, -1).focus();
  return appendCubismParameterCard(card, index, cubismField(item, "Name", lower));
}

function readCubismTriggerItem(card, original, lower) {
  const item = { ...original };
  writeCubismInputs(card, cubismTriggerFields, item, original, lower);
  const id = cubismField(item, "Id", lower) ?? cubismField(item, "Parameter", lower);
  if (typeof id !== "string" || !id.trim()) return null;
  writeCubismField(item, "Id", lower, id);
  writeCubismField(item, "Parameter", lower, undefined);
  const key = card.dataset.thresholdKey;
  const previous = cubismField(original, key, lower) ?? [];
  const thresholds = [];
  for (const row of card.querySelector("[data-thresholds]").children) {
    const previousRow = previous[Number(row.dataset.index)];
    const threshold = { ...previousRow };
    writeCubismInputs(row, cubismThresholdFields, threshold, previousRow, lower);
    if (key === "TriggerValues") {
      writeCubismField(threshold, "Direction", lower, undefined);
      writeCubismField(threshold, "Direction", lower, Number(cubismInput(row, "Direction").value));
    }
    const motion = cubismField(threshold, "Motion", lower);
    if (typeof motion !== "string" || !motion.trim()) return null;
    thresholds.push(threshold);
  }
  writeCubismField(item, "TriggerValues", lower, undefined);
  writeCubismField(item, "Items", lower, thresholds);
  return item;
}

function addCubismAreaTriggerItem(lower, item, index) {
  const card = $("cubism-area-trigger-item").content.firstElementChild.cloneNode(true);
  fillCubismInputs(card, cubismAreaTriggerFields, {}, item, lower);
  const sources = cubismField(item, "TriggerAreas", lower);
  if (Array.isArray(sources)) {
    cubismInput(card, "TriggerAreas").value = sources
      .map(source => typeof source === "string" ? source : cubismField(source, "Name", lower))
      .filter(source => typeof source === "string").join("\n");
  }
  return appendCubismParameterCard(card, index, cubismField(item, "Name", lower));
}

function readCubismAreaTriggerItem(card, original, lower) {
  const item = { ...original };
  writeCubismInputs(card, cubismAreaTriggerFields, item, original, lower);
  const target = cubismField(item, "TargetArea", lower);
  const sources = cubismInput(card, "TriggerAreas").value.split(/\r?\n/).map(source => source.trim()).filter(Boolean);
  if (typeof target !== "string" || !target.trim() || !sources.length) return null;
  writeCubismField(item, "TriggerAreas", lower, sources);
  return item;
}

function addCubismItem(kind, lower, item, index) {
  if (kind.loop) return addCubismLoopItem(lower, item, index);
  if (kind.trigger) return addCubismTriggerItem(lower, item, index);
  if (kind.areaTrigger) return addCubismAreaTriggerItem(lower, item, index);
  if (kind.drag) {
    const card = $("cubism-drag-item").content.firstElementChild.cloneNode(true);
    fillCubismInputs(card, cubismDragFields, cubismDragDefaults, item, lower);
    return appendCubismParameterCard(card, index, cubismField(item, "Name", lower));
  }
  const card = $("cubism-controller-item").content.firstElementChild.cloneNode(true);
  const field = name => card.querySelector(`[name="${name}"]`);
  const read = key => cubismField(item, key, lower);
  card.dataset.index = index;
  card.querySelector("legend").textContent = read("Name") || "新设置项";
  card.querySelector("[data-target-label]").textContent = `${kind.target}（每行一个）`;
  field("itemName").value = read("Name") ?? "";
  field("itemText").value = read("Text") ?? "";
  field("targetIds").value = Array.isArray(read("Ids")) ? read("Ids").join("\n") : "";
  field("itemHidden").checked = cubismEnabled(read("Hidden") ?? false);
  const input = field("initialValue");
  if (kind.color) {
    card.querySelector("[data-value-label]").remove();
    card.querySelector("[data-color-label]").hidden = false;
    const color = field("initialColor");
    color.disabled = false;
    color.value = slotColorHex(read("Value"));
  } else {
    card.querySelector("[data-color-label]").remove();
    const value = read("Value") ?? (kind.percent ? 1 : 0);
    card.querySelector("[data-value-label] span").textContent = kind.percent ? "初始不透明度（%）" : "初始参数值";
    if (kind.percent) {
      input.min = "0";
      input.max = "100";
    }
    input.value = kind.percent ? Number(value) * 100 : value;
  }
  if (kind.keys) {
    const rows = card.querySelector("[data-keys]");
    function addKey(choice, previousIndex) {
      const row = $("cubism-key-value").content.firstElementChild.cloneNode(true);
      row.dataset.index = previousIndex;
      const name = row.querySelector('[name="keyName"]');
      const value = row.querySelector('[name="keyValue"]');
      name.value = cubismField(choice, "Key", lower) ?? "";
      value.value = cubismField(choice, "Value", lower) ?? 0;
      row.querySelector("[data-use-key]").onclick = () => { input.value = value.value; };
      row.querySelector("[data-earlier]").onclick = () => row.previousElementSibling?.before(row);
      row.querySelector("[data-later]").onclick = () => row.nextElementSibling?.after(row);
      row.querySelector("[data-remove-key]").onclick = () => row.remove();
      rows.append(row);
      return name;
    }
    card.querySelector("[data-keys-section]").hidden = false;
    const choices = read("KeyValues");
    if (Array.isArray(choices)) choices.forEach(addKey);
    card.querySelector("[data-add-key]").onclick = () => addKey({}, -1).focus();
  }
  card.querySelector("[data-remove-item]").onclick = () => card.remove();
  cubismItems.append(card);
  return field("itemName");
}

function renderCubismSettings() {
  cubismItems.replaceChildren();
  const { kind, key, entries, lower } = cubismSettings();
  if (kind.drag || kind.areaTrigger) {
    const { areas, modern } = lists();
    const names = [...new Set(areas.map(area => cubismField(area, "Name", !modern) ?? cubismField(area, "Id", !modern))
      .filter(name => typeof name === "string" && name.trim()))];
    $("cubism-touch-areas").replaceChildren(...names.map(name => new Option(name, name)));
  }
  const source = entries?.[key];
  cubismForm.elements.enabled.checked = Boolean(source) && cubismEnabled(cubismField(source, "Enabled", lower));
  const items = Array.isArray(source) ? source : cubismField(source, "Items", lower);
  if (Array.isArray(items)) items.forEach((item, index) => {
    if (item && typeof item === "object") addCubismItem(kind, lower, item, index);
  });
}

cubismForm.elements.controller.addEventListener("change", renderCubismSettings);
$("add-cubism-control").addEventListener("click", () => {
  if (!config || config.type === 9) return;
  const { kind, lower } = cubismSettings();
  if (!cubismItems.children.length) cubismForm.elements.enabled.checked = true;
  addCubismItem(kind, lower, {}, -1).focus();
});
cubismForm.addEventListener("submit", event => {
  event.preventDefault();
  if (!config || config.type === 9) return;
  const { kind, location, group, key, entries, lower } = cubismSettings();
  const source = entries?.[key];
  const previousItems = Array.isArray(source) ? source : cubismField(source, "Items", lower) ?? [];
  const write = (record, property, value) => writeCubismField(record, property, lower, value);
  const items = [], names = new Set();
  for (const card of cubismItems.children) {
    const original = previousItems[Number(card.dataset.index)];
    if (kind.loop) {
      const loop = readCubismLoopItem(card, original, lower);
      if (!loop) return status("请填写至少一个参数 ID。", true);
      items.push(loop);
      continue;
    }
    if (kind.trigger) {
      const trigger = readCubismTriggerItem(card, original, lower);
      if (!trigger) return status("请填写参数 ID 和每条阈值的触发动作。", true);
      items.push(trigger);
      continue;
    }
    if (kind.areaTrigger) {
      const trigger = readCubismAreaTriggerItem(card, original, lower);
      if (!trigger) return status("请填写目标区域和至少一个触发区域。", true);
      items.push(trigger);
      continue;
    }
    const item = { ...original };
    if (kind.drag) {
      writeCubismInputs(card, cubismDragFields, item, original, lower);
      const area = cubismField(item, "HitArea", lower) || cubismField(item, "Name", lower);
      const parameter = cubismField(item, "Id", lower);
      if (typeof area !== "string" || !area.trim() || typeof parameter !== "string" || !parameter.trim()) {
        return status("请填写参数 ID，以及触控区或兼作触控区的名称。", true);
      }
      items.push(item);
      continue;
    }
    const field = name => card.querySelector(`[name="${name}"]`);
    const name = field("itemName").value.trim();
    const ids = [...new Set(field("targetIds").value.split(/\r?\n/).map(id => id.trim()).filter(Boolean))];
    if (!name || !ids.length || names.has(name)) return status("请为每项填写唯一名称和至少一个目标 ID。", true);
    names.add(name);
    write(item, "Name", name);
    write(item, "Ids", ids);
    const text = field("itemText").value.trim();
    if (text || cubismField(item, "Text", lower) !== undefined) write(item, "Text", text);
    const hidden = field("itemHidden").checked;
    if (hidden || cubismField(item, "Hidden", lower) !== undefined) write(item, "Hidden", hidden);
    const before = cubismField(item, "Value", lower);
    if (kind.color) write(item, "Value", slotColorValue(field("initialColor"), before));
    else {
      const value = field("initialValue").valueAsNumber;
      write(item, "Value", kind.percent ? before * 100 === value ? before : value / 100 : value);
    }
    if (kind.keys) {
      const previous = cubismField(item, "KeyValues", lower) ?? [];
      const choices = [];
      for (const row of card.querySelector("[data-keys]").children) {
        const label = row.querySelector('[name="keyName"]').value.trim();
        if (!label) return status("请填写参数预设名称。", true);
        const choice = { ...previous[Number(row.dataset.index)] };
        write(choice, "Key", label);
        write(choice, "Value", row.querySelector('[name="keyValue"]').valueAsNumber);
        choices.push(choice);
      }
      if (choices.length || Array.isArray(cubismField(item, "KeyValues", lower))) write(item, "KeyValues", choices);
    }
    items.push(item);
  }
  const result = Array.isArray(source) ? {} : { ...source };
  write(result, "Enabled", cubismForm.elements.enabled.checked);
  write(result, "Items", items);
  (location[group] ??= {})[key] = result;
  renderCubismSettings();
  used();
});

async function switchModel() {
  const member = $("model").value;
  if (!drafts.has(member)) drafts.set(member, await window.tool.model(member));
  const document = drafts.get(member);
  config = document.config;
  selected = undefined;
  for (const id of ["spine-intimacy", "spine-slot-colors", "spine-slot-opacity"]) $(id).hidden = config.type !== 9;
  $("cubism-controllers").hidden = config.type === 9;
  if (config.type === 9) cubismItems.replaceChildren();
  else renderCubismSettings();
  if (config.type === 9) {
    const settings = config.controllers?.intimacy_system ?? {};
    for (const input of $("intimacy-form").querySelectorAll("input")) {
      if (input.type === "checkbox") input.checked = Boolean(settings[input.name]);
      else input.value = settings[input.name] ?? (input.name === "bonus_limit" ? -1 : 0);
    }
    for (const kind of ["color", "opacity"]) renderSlotSettings(kind, document.slotIds);
  } else for (const kind of ["color", "opacity"]) $(`slot-${kind}-items`).replaceChildren();
  renderList();
  renderForm();
}

$("intimacy-form").addEventListener("submit", event => {
  event.preventDefault();
  if (config?.type !== 9) return;
  const settings = {...config.controllers?.intimacy_system};
  for (const input of event.currentTarget.querySelectorAll("input")) {
    if (input.type === "checkbox") settings[input.name] = input.checked;
    else {
      const value = input.valueAsNumber;
      if (!Number.isInteger(value) || value < -2147483648 || value > 2147483647) return status("好感度设置超出整数范围。", true);
      settings[input.name] = value;
    }
  }
  if (settings.init_value < settings.min_value || settings.init_value > settings.max_value) {
    return status("初始好感度需在最小值和最大值之间。", true);
  }
  config.controllers ??= {};
  config.controllers.intimacy_system = settings;
  used();
});

async function open(folder) {
  if (dirty.size && !window.confirm("切换来源会清除当前草稿。继续吗？")) return;
  const source = await window.tool.open(folder);
  if (!source) return;
  project = source;
  drafts.clear();
  dirty.clear();
  config = selected = undefined;
  $("project-title").textContent = source.name;
  $("project-path").textContent = source.path;
  $("model").replaceChildren(...source.models.map(model => new Option(model.label, model.path)));
  for (const item of document.querySelectorAll("[data-choice]")) item.textContent = "";
  $("workspace").hidden = !source.models.length;
  $("delivery").hidden = false;
  $("extension").hidden = source.kind !== "wpk";
  if (source.models.length) await switchModel();
  status("");
}

$("open-source").addEventListener("click", () => execute(() => open(false)));
$("open-folder").addEventListener("click", () => execute(() => open(true)));
$("copy-mcp-config").addEventListener("click", () => execute(async () => {
  if (await window.tool.copyMcpConfig()) status("已复制 MCP 配置。");
}));
$("model").addEventListener("change", () => execute(switchModel));
$("search").addEventListener("input", renderList);
for (const tab of ["motion", "hit"]) {
  $(`${tab}-tab`).addEventListener("click", () => {
    kind = tab;
    selected = undefined;
    for (const key of ["motion", "hit"]) $(`${key}-tab`).setAttribute("aria-pressed", String(key === tab));
    renderList();
    renderForm();
  });
}
$("add").addEventListener("click", () => { selected = { group: selected?.group ?? "", row: {}, index: -1 }; renderForm(); });
$("event-earlier").addEventListener("click", () => moveSelectedEvent(-1));
$("event-later").addEventListener("click", () => moveSelectedEvent(1));
$("remove").addEventListener("click", () => {
  const { motions, areas } = lists();
  removeSelected(motions, areas);
  selected = undefined;
  used();
});
for (const button of document.querySelectorAll("[data-option]")) {
  button.addEventListener("click", () => execute(async () => {
    const name = await window.tool.option(button.dataset.option);
    if (name) document.querySelector(`[data-choice="${button.dataset.option}"]`).textContent = name;
  }));
}
$("inspect").addEventListener("click", () => execute(async () => {
  $("metadata-content").textContent = JSON.stringify(await window.tool.inspect(), null, 2);
  $("metadata").showModal();
}));
$("close-info").addEventListener("click", () => $("metadata").close());
for (const [target, mode, format] of [["base", "base", "wpk"], ["lpk", "base", "lpk"], ["extension", "extension", "wpk"]]) {
  $(`export-${target}`).addEventListener("click", () => execute(async () => {
    const edits = mode === "base" ? Object.fromEntries([...dirty].map(name => [name, drafts.get(name).config])) : {};
    const result = await window.tool.export(mode, edits, format);
    if (result) status(`已导出 ${result.path}`);
  }));
}
