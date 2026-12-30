const urlInput = document.getElementById("url-input");
const mp3Input = document.getElementById("mp3-input");
const downloadBtn = document.getElementById("download-btn");
const taskStatus = document.getElementById("task-status");
const historyList = document.getElementById("history");

const STAGE_LABELS = {
  queued: "排队中...",
  parsing: "解析链接中",
  fetching_info: "获取视频信息中",
  downloading: "下载中",
  converting_mp3: "转换成MP3",
  done: "完成",
  error: "出错",
};

downloadBtn.addEventListener("click", () => {
  const url = urlInput.value.trim();
  if (!url) return;
  startDownload(url);
});

urlInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") downloadBtn.click();
});

async function startDownload(url) {
  downloadBtn.disabled = true;
  taskStatus.innerHTML = "正在提交...";

  const res = await fetch("/api/douyin/download", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url, mp3: mp3Input.checked }),
  });
  const data = await res.json();

  if (data.error) {
    taskStatus.innerHTML = `<span class="error">${data.error}</span>`;
    downloadBtn.disabled = false;
    return;
  }

  pollDownloadStatus(data.task_id);
}

function pollDownloadStatus(taskId) {
  const timer = setInterval(async () => {
    const res = await fetch("/api/douyin/download/status/" + taskId);
    const task = await res.json();
    renderTaskStatus(task);

    if (task.stage === "done" || task.stage === "error") {
      clearInterval(timer);
      downloadBtn.disabled = false;
      if (task.stage === "done") {
        addHistoryEntry(task);
        urlInput.value = "";
      }
    }
  }, 1000);
}

function renderTaskStatus(task) {
  const label = STAGE_LABELS[task.stage] || task.stage;
  if (task.stage === "error") {
    taskStatus.innerHTML = `<span class="error">${task.error}</span>`;
    return;
  }
  const title = task.title ? `《${task.title}》` : "";
  const percent = typeof task.percent === "number" ? ` ${task.percent.toFixed(1)}%` : "";
  taskStatus.textContent = `${title}${label}${percent}`;
}

function formatSize(bytes) {
  if (!bytes) return "";
  return (bytes / 1024 / 1024).toFixed(1) + " MB";
}

function addHistoryEntry(task) {
  const li = document.createElement("li");
  const filename = task.output_path.split(/[\\/]/).pop();
  const size = formatSize(task.size);
  const meta = task.audio_only
    ? ["MP3音频", size].filter(Boolean).join(" · ")
    : [task.quality, size].filter(Boolean).join(" · ");

  const label = document.createElement("span");
  label.textContent = `《${task.title}》下载完成${meta ? "（" + meta + "）" : ""} - `;

  const openLink = document.createElement("a");
  openLink.href = `/douyin_downloads/${encodeURIComponent(filename)}`;
  openLink.target = "_blank";
  openLink.textContent = "打开文件";

  const locLink = document.createElement("a");
  locLink.href = "#";
  locLink.textContent = "打开文件所在位置";
  locLink.addEventListener("click", async (e) => {
    e.preventDefault();
    const res = await fetch("/api/open-location", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: task.output_path }),
    });
    const data = await res.json();
    if (data.error) alert("打开失败：" + data.error);
  });

  li.append(label, openLink, document.createTextNode(" · "), locLink);
  historyList.prepend(li);
}