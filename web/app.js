const groupList = document.getElementById("groupList");
const deviceList = document.getElementById("deviceList");
const refreshDevicesBtn = document.getElementById("refreshDevices");
const playBtn = document.getElementById("playBtn");
const stopBtn = document.getElementById("stopBtn");
const statusText = document.getElementById("statusText");
const statusDesc = document.getElementById("statusDesc");
const selectedTitle = document.getElementById("selectedTitle");
const selectedUrl = document.getElementById("selectedUrl");
const modal = document.getElementById("castModal");
const modalTitle = document.getElementById("modalTitle");
const modalUrl = document.getElementById("modalUrl");
const modalStatusText = document.getElementById("modalStatusText");
const modalStatusDesc = document.getElementById("modalStatusDesc");
const closeModalBtn = document.getElementById("closeModal");

const state = {
  groups: [],
  selectedItem: null,
  selectedDevice: null,
  mode: "direct",
  sessionId: null,
};

function setStatus(title, desc) {
  statusText.textContent = title;
  statusDesc.textContent = desc;
  modalStatusText.textContent = title;
  modalStatusDesc.textContent = desc;
}

function flattenGroups(data) {
  return data.map((entry) => ({
    name: entry.name,
    items: entry.playlist || [],
  }));
}

async function fetchPlaylist() {
  const resp = await fetch("/playlist");
  const payload = await resp.json();
  if (!resp.ok) {
    setStatus("加载失败", payload.detail || "播放列表读取失败");
    return;
  }
  state.groups = flattenGroups(payload.data || []);
  renderGroups();
}

function renderGroups() {
  groupList.innerHTML = "";
  if (state.groups.length === 0) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "暂无剧集";
    groupList.appendChild(empty);
    return;
  }

  state.groups.forEach((group) => {
    const section = document.createElement("section");
    section.className = "group";

    const title = document.createElement("h3");
    title.textContent = group.name || "未命名剧集";
    section.appendChild(title);

    const list = document.createElement("ul");
    list.className = "episode-list";
    if (group.items.length === 0) {
      const li = document.createElement("li");
      li.textContent = "暂无集数";
      list.appendChild(li);
    } else {
      group.items.forEach((item) => {
        const li = document.createElement("li");
        li.textContent = item.name;
        li.addEventListener("click", () => selectItem(group.name, item, li));
        list.appendChild(li);
      });
    }
    section.appendChild(list);
    groupList.appendChild(section);
  });
}

function selectItem(groupName, item, node) {
  state.selectedItem = item;
  document.querySelectorAll(".episode-list li").forEach((el) => {
    el.classList.toggle("is-active", el === node);
  });
  selectedTitle.textContent = `${groupName} - ${item.name}`;
  selectedUrl.textContent = item.url;
  modalTitle.textContent = `${groupName} - ${item.name}`;
  modalUrl.textContent = item.url;
  openModal();
}

async function fetchDevices() {
  const resp = await fetch("/devices?refresh=true");
  const payload = await resp.json();
  if (!resp.ok) {
    setStatus("设备扫描失败", payload.detail || "无法获取设备列表");
    return;
  }
  renderDevices(payload.data || []);
}

function renderDevices(devices) {
  deviceList.innerHTML = "";
  if (devices.length === 0) {
    const li = document.createElement("li");
    li.textContent = "未发现设备";
    deviceList.appendChild(li);
    return;
  }
  devices.forEach((device) => {
    const li = document.createElement("li");
    li.innerHTML = `<strong>${device.name}</strong><div class="muted">${device.addr}</div>`;
    li.addEventListener("click", () => selectDevice(device, li));
    deviceList.appendChild(li);
  });
}

function selectDevice(device, node) {
  state.selectedDevice = device;
  document.querySelectorAll("#deviceList li").forEach((el) => {
    el.classList.toggle("is-active", el === node);
  });
}

async function startCast() {
  if (!state.selectedItem) {
    setStatus("未选择节目", "请选择要播放的 m3u8");
    return;
  }
  if (!state.selectedDevice) {
    setStatus("未选择设备", "请选择要投屏的设备");
    return;
  }
  setStatus("投屏中", "正在请求播放...");
  const params = new URLSearchParams({
    device_id: state.selectedDevice.id,
    url: state.selectedItem.url,
    mode: state.mode,
  });
  const resp = await fetch(`/cast?${params.toString()}`, { method: "POST" });
  const payload = await resp.json();
  if (!resp.ok) {
    setStatus("投屏失败", payload.detail || "播放失败");
    return;
  }
  state.sessionId = payload.data.session_id;
  const modeText = payload.data.mode === "transcode" ? "转码" : "透传";
  setStatus("播放中", `模式: ${modeText}，已推送到设备`);
}

async function stopCast() {
  if (!state.sessionId) {
    setStatus("无需停止", "当前没有投屏会话");
    return;
  }
  const params = new URLSearchParams({ session_id: state.sessionId });
  const resp = await fetch(`/stop?${params.toString()}`, { method: "POST" });
  const payload = await resp.json();
  if (!resp.ok) {
    setStatus("停止失败", payload.detail || "无法停止播放");
    return;
  }
  state.sessionId = null;
  setStatus("已停止", "投屏已停止");
}

function openModal() {
  modal.setAttribute("aria-hidden", "false");
  modal.classList.add("is-open");
  setStatus("待命", "请选择设备并播放");
  fetchDevices();
}

function closeModal() {
  modal.setAttribute("aria-hidden", "true");
  modal.classList.remove("is-open");
}

function bindModeButtons() {
  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".mode-btn").forEach((el) => {
        el.classList.remove("is-active");
      });
      btn.classList.add("is-active");
      state.mode = btn.dataset.mode;
    });
  });
}

refreshDevicesBtn.addEventListener("click", fetchDevices);
playBtn.addEventListener("click", startCast);
stopBtn.addEventListener("click", stopCast);
closeModalBtn.addEventListener("click", closeModal);
modal.addEventListener("click", (event) => {
  if (event.target.dataset.close === "true") {
    closeModal();
  }
});

bindModeButtons();
fetchPlaylist();
