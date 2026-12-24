const themes = [
  {
    id: "jelly",
    num: "01",
    name: "果冻海湾",
    short: "果冻高光 · 粗描边 · 奶白面板",
    desc: "像一颗弹进海里的果冻。亮青天空、糖果色升级卡和鼓鼓的黄色按钮，最直白地做出 QQ 弹弹的手感。",
    traits: ["果冻高光", "粗描边与厚底阴影", "奶白圆角操作台", "最软弹"]
  },
  {
    id: "gummy",
    num: "02",
    name: "软糖奇航",
    short: "暖橘落日 · 四列底栏 · 糖纸按钮",
    desc: "落日暖橘配青绿海浪，底部是一整条柜台式操作台，角色站在柜台后。升级卡像一排软糖，颜色更暖、更热闹。",
    traits: ["暖色落日海面", "底部横向操作台", "四列糖果升级卡", "最像街机主菜单"]
  },
  {
    id: "bubble",
    num: "03",
    name: "泡泡派对",
    short: "紫蓝夜海 · 泡泡 · 霓虹描边",
    desc: "紫蓝夜色和漂浮泡泡，右侧是一整块发光面板，角色在左边登场。按钮和卡片用青粉霓虹描边，夜晚感最强。",
    traits: ["夜海与漂浮泡泡", "左侧角色 / 右侧面板", "霓虹青粉描边", "最闪、最梦幻"]
  },
  {
    id: "comic",
    num: "04",
    name: "跳跳绘本",
    short: "太阳芒 · 漫画网点 · 贴纸面板",
    desc: "太阳芒、网点、红黄蓝撞色和斜贴的纸页面板，像一张会弹起来的漫画封面。按钮有硬轮廓和错位阴影，最跳脱。",
    traits: ["漫画网点与太阳芒", "纸页贴纸面板", "红黄蓝撞色", "最有动感"]
  }
];

const params = new URLSearchParams(window.location.search);
const storedChoice = readStoredChoice();
const requestedTheme = params.get("theme");
let activeId = themes.some((theme) => theme.id === requestedTheme) ? requestedTheme : (themes.some((theme) => theme.id === storedChoice) ? storedChoice : themes[0].id);
let viewMode = params.get("view") === "compare" ? "compare" : "single";
let markedId = storedChoice;
let toastTimer = 0;

const themeTabs = document.getElementById("themeTabs");
const artboardGrid = document.getElementById("artboardGrid");
const artboardTemplate = document.getElementById("artboardTemplate");
const directionIndex = document.getElementById("directionIndex");
const directionName = document.getElementById("directionName");
const directionDesc = document.getElementById("directionDesc");
const traitList = document.getElementById("traitList");
const pickBtn = document.getElementById("pickBtn");
const pickHint = document.getElementById("pickHint");
const toast = document.getElementById("toast");

function readStoredChoice() {
  try {
    return window.localStorage.getItem("bigfish-menu-direction");
  } catch (error) {
    return null;
  }
}

function writeStoredChoice(id) {
  try {
    window.localStorage.setItem("bigfish-menu-direction", id);
  } catch (error) {
    return;
  }
}

function findTheme(id) {
  return themes.find((theme) => theme.id === id) || themes[0];
}

function buildThemeTabs() {
  themeTabs.innerHTML = "";
  themes.forEach((theme) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "theme-tab";
    button.dataset.theme = theme.id;
    button.innerHTML = [
      '<span class="theme-swatch ' + theme.id + '" aria-hidden="true"></span>',
      '<span class="theme-tab-copy"><strong>' + theme.name + '</strong><small>' + theme.short + '</small></span>',
      '<span class="theme-tab-num">' + theme.num + '</span>'
    ].join("");
    button.addEventListener("click", () => {
      activeId = theme.id;
      viewMode = "single";
      render();
    });
    themeTabs.appendChild(button);
  });
}

function makeArtboard(themeId) {
  const fragment = artboardTemplate.content.cloneNode(true);
  const artboard = fragment.querySelector(".menu-art");
  artboard.dataset.theme = themeId;
  return fragment;
}

function makeCell(theme, showMeta) {
  const cell = document.createElement("article");
  cell.className = "artboard-cell";
  cell.dataset.theme = theme.id;
  if (showMeta) {
    const meta = document.createElement("div");
    meta.className = "cell-meta";
    meta.innerHTML = [
      '<span class="cell-num">' + theme.num + '</span>',
      '<h3 class="cell-name">' + theme.name + '</h3>',
      '<span class="cell-short">' + theme.short + '</span>'
    ].join("");
    cell.appendChild(meta);
  }
  const frame = document.createElement("div");
  frame.className = "artboard-frame";
  frame.appendChild(makeArtboard(theme.id));
  cell.appendChild(frame);
  return cell;
}

function render() {
  artboardGrid.innerHTML = "";
  artboardGrid.classList.toggle("is-compare", viewMode === "compare");
  document.body.dataset.view = viewMode;

  if (viewMode === "compare") {
    themes.forEach((theme) => artboardGrid.appendChild(makeCell(theme, true)));
  } else {
    artboardGrid.appendChild(makeCell(findTheme(activeId), false));
  }

  document.querySelectorAll(".theme-tab").forEach((button) => {
    const isActive = button.dataset.theme === activeId;
    button.classList.toggle("is-active", isActive);
    button.setAttribute("aria-pressed", String(isActive));
  });

  document.querySelectorAll(".view-btn").forEach((button) => {
    const isActive = button.dataset.mode === viewMode;
    button.classList.toggle("is-active", isActive);
    button.setAttribute("aria-pressed", String(isActive));
  });

  const theme = findTheme(activeId);
  directionIndex.textContent = theme.num + " / 04";
  directionName.textContent = theme.name;
  directionDesc.textContent = theme.desc;
  traitList.innerHTML = "";
  theme.traits.forEach((trait) => {
    const chip = document.createElement("span");
    chip.className = "trait";
    chip.textContent = trait;
    traitList.appendChild(chip);
  });

  const isMarked = markedId === activeId;
  pickBtn.classList.toggle("is-selected", isMarked);
  pickBtn.setAttribute("aria-pressed", String(isMarked));
  pickBtn.textContent = isMarked ? "已标记「" + theme.name + "」" : "在页面标记选择";
  pickHint.textContent = isMarked
    ? "本机已记录；回到对话告诉我编号即可"
    : "只在本机标记；回到对话告诉我编号即可";
}

function showToast(message) {
  window.clearTimeout(toastTimer);
  toast.textContent = message;
  toast.classList.add("is-visible");
  toastTimer = window.setTimeout(() => toast.classList.remove("is-visible"), 2600);
}

document.querySelectorAll(".view-btn").forEach((button) => {
  button.addEventListener("click", () => {
    viewMode = button.dataset.mode;
    render();
  });
});

pickBtn.addEventListener("click", () => {
  const theme = findTheme(activeId);
  markedId = theme.id;
  writeStoredChoice(theme.id);
  render();
  showToast("已在本机标记 " + theme.num + "「" + theme.name + "」。回到对话告诉我编号即可。");
});

document.addEventListener("keydown", (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey) {
    return;
  }
  const number = Number(event.key);
  if (number >= 1 && number <= themes.length) {
    activeId = themes[number - 1].id;
    viewMode = "single";
    render();
    return;
  }
  if (event.key.toLowerCase() === "c") {
    viewMode = viewMode === "single" ? "compare" : "single";
    render();
  }
});

buildThemeTabs();
render();
