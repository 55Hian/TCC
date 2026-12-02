import { api, addCell, formatTime, startStream, stopStream } from "../api.js";

let wasRunning = false;
let loading = false;

const dateFmt = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short" });
const timeFmt = new Intl.DateTimeFormat("pt-BR", { timeStyle: "medium" });

function formatDateOnly(iso) {
  return iso ? dateFmt.format(new Date(iso)) : "—";
}

function formatTimeOnly(iso) {
  return iso ? timeFmt.format(new Date(iso)) : "—";
}

function closeMediaModal() {
  const dialog = document.getElementById("mediaModal");
  const body = document.getElementById("mediaModalBody");
  if (!dialog) return;
  const video = body.querySelector("video");
  if (video) {
    video.pause();
    video.removeAttribute("src");
    video.load();
  }
  body.replaceChildren();
  if (dialog.open) dialog.close();
}

function openMediaModal(type, url, title) {
  const dialog = document.getElementById("mediaModal");
  const titleEl = document.getElementById("mediaModalTitle");
  const body = document.getElementById("mediaModalBody");
  if (!dialog || !url) return;
  closeMediaModal();
  titleEl.textContent = title || "Evidência";
  if (type === "video") {
    const video = document.createElement("video");
    video.src = url;
    video.controls = true;
    video.autoplay = true;
    video.playsInline = true;
    body.append(video);
  } else {
    const img = document.createElement("img");
    img.src = url;
    img.alt = title || "Evidência";
    body.append(img);
  }
  dialog.showModal();
}

function renderTable(element, rows, columns, empty) {
  element.replaceChildren();
  if (!rows.length) {
    const row = document.createElement("tr");
    addCell(row, empty, "muted-cell").colSpan = columns.length;
    element.append(row);
    return;
  }
  for (const record of rows) {
    const row = document.createElement("tr");
    for (const column of columns) column(row, record);
    element.append(row);
  }
}

function renderThumb(row, url, alt, title, className = "face-thumb") {
  const cell = document.createElement("td");
  if (url) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "thumb-button";
    btn.title = title;
    btn.addEventListener("click", () => openMediaModal("image", url, title));
    const img = document.createElement("img");
    img.src = url;
    img.alt = alt;
    img.className = className;
    img.loading = "lazy";
    btn.append(img);
    cell.append(btn);
  } else {
    cell.textContent = "—";
    cell.className = "muted-cell";
  }
  row.append(cell);
}

const EFFICIENCY_MAP = {
  completa: { label: "Completa", cls: "good" },
  so_produto: { label: "Só produto", cls: "busy" },
  so_rosto: { label: "Só rosto", cls: "busy" },
  apenas_balanca: { label: "Apenas balança", cls: "neutral" },
};

function renderEfficiency(row, item) {
  const cell = document.createElement("td");
  const info = EFFICIENCY_MAP[item.classificacao] || EFFICIENCY_MAP.apenas_balanca;
  const pill = document.createElement("span");
  pill.className = `state-pill ${info.cls}`;
  pill.textContent = info.label;
  cell.append(pill);
  row.append(cell);
}

function renderMovement(row, item) {
  const cell = document.createElement("td");
  const isEntry = item.tipo_movimento === "entrada" || item.estado === "entrada" || Number(item.variacao_peso) > 0;
  const pill = document.createElement("span");
  pill.className = `state-pill ${isEntry ? "good" : "bad"}`;
  pill.textContent = isEntry ? "↑ Entrada" : "↓ Saída";
  cell.append(pill);
  row.append(cell);
}

function renderVideoThumb(row, item) {
  const cell = document.createElement("td");
  if (item.video_status === "concluida" && item.video_url) {
    const ref = item.id_variacao ? `#${item.id_variacao}` : (item.id_event ? `#${item.id_event}` : `#${item.id}`);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "video-thumb";
    btn.title = `Reproduzir clipe ${ref}`;
    btn.addEventListener("click", () => openMediaModal("video", item.video_url, `Clipe da movimentação ${ref}`));
    const posterUrl = item.gondola_url || item.ambiente_url || item.rosto_url;
    if (posterUrl) {
      const img = document.createElement("img");
      img.src = posterUrl;
      img.alt = `Clipe ${ref}`;
      img.loading = "lazy";
      btn.append(img);
    }
    const play = document.createElement("span");
    play.className = "video-play";
    play.setAttribute("aria-hidden", "true");
    play.textContent = "▶";
    btn.append(play);
    cell.append(btn);
  } else {
    cell.textContent = item.video_status || "Sem clipe";
    cell.className = "muted-cell";
  }
  row.append(cell);
}

function renderScaleClip(row, item) {
  const cell = document.createElement("td");
  if (item.video_status === "concluida" && item.video_url) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "text-button";
    btn.textContent = `▶ Clipe · #${item.id}`;
    btn.addEventListener("click", () => openMediaModal("video", item.video_url, `Clipe da leitura #${item.id}`));
    cell.append(btn);
  } else {
    cell.textContent = item.video_status || "Sem clipe";
    cell.className = "muted-cell";
  }
  row.append(cell);
}

function showStream() {
  const frame = document.getElementById("dashboardCameraFrame");
  if (!wasRunning) stopStream(frame);
  startStream(frame);
  frame.hidden = false;
  document.getElementById("dashboardCameraPlaceholder").hidden = true;
  document.getElementById("dashboardLiveLabel").hidden = false;
  wasRunning = true;
}

export function init() {
  const dialog = document.getElementById("mediaModal");
  const closeBtn = document.getElementById("mediaModalClose");
  if (closeBtn) closeBtn.addEventListener("click", closeMediaModal);
  if (dialog) {
    dialog.addEventListener("click", (e) => {
      if (e.target === dialog) closeMediaModal();
    });
    dialog.addEventListener("cancel", (e) => {
      e.preventDefault();
      closeMediaModal();
    });
  }
}

export function leave() {
  stopStream(document.getElementById("dashboardCameraFrame"));
  wasRunning = false;
}

export async function refresh() {
  if (loading) return;
  loading = true;
  try {
    const [data, monitor] = await Promise.all([
      api("/api/dashboard"),
      api("/api/monitoramento/status"),
    ]);
    document.getElementById("kpiEvents").textContent = data.resumo.interacoes_24h;
    document.getElementById("kpiScale").textContent = data.resumo.variacoes_24h;
    document.getElementById("kpiCorrelations").textContent = data.resumo.correlacoes_24h;
    document.getElementById("kpiVideos").textContent = data.resumo.clipes_pendentes_ou_com_erro;
    document.getElementById("dashboardMonitorState").textContent = monitor.status;
    document.getElementById("dashboardMonitorState").className = `state-pill ${monitor.status === "rodando" ? "good" : monitor.status === "erro" ? "bad" : "neutral"}`;
    document.getElementById("dashboardModel").textContent = `Modelo ativo: ${data.modelo_ativo || "—"}`;
    if (monitor.status === "rodando") showStream();
    else {
      if (!["iniciando", "aguardando_camera"].includes(monitor.status)) stopStream(document.getElementById("dashboardCameraFrame"));
      wasRunning = false;
      document.getElementById("dashboardCameraFrame").hidden = true;
      document.getElementById("dashboardLiveLabel").hidden = true;
      document.getElementById("dashboardCameraPlaceholder").hidden = false;
      document.querySelector("#dashboardCameraPlaceholder strong").textContent = monitor.status === "erro" ? "Falha no monitoramento" : "Monitoramento parado";
      document.querySelector("#dashboardCameraPlaceholder span:last-child").textContent = monitor.erro || "Inicie o monitoramento gôndola para ver detecções e pontos da mão.";
    }
    renderTable(document.getElementById("dashboardEvents"), data.eventos, [
      (row, item) => addCell(row, formatTime(item.timestamp)),
      (row, item) => addCell(row, item.produto),
      (row, item) => addCell(row, item.id),
    ], "Nenhuma interação registrada.");
    renderTable(document.getElementById("dashboardScale"), data.balanca, [
      (row, item) => addCell(row, formatTime(item.timestamp)),
      (row, item) => addCell(row, item.variacao_peso),
      renderScaleClip,
      (row, item) => addCell(row, item.id),
    ], "Nenhuma variação registrada.");
    const eff = data.eficiencia || {};
    const effEl = document.getElementById("factEfficiency");
    if (effEl) {
      effEl.textContent = eff.total
        ? `Total: ${eff.total} · Produto: ${eff.pct_produto}% · Rosto: ${eff.pct_rosto}% · Completa: ${eff.pct_completa}%`
        : "Sem movimentações ainda";
    }
    renderTable(document.getElementById("dashboardCorrelations"), data.fato || [], [
      (row, item) => addCell(row, formatDateOnly(item.timestamp)),
      (row, item) => addCell(row, formatTimeOnly(item.timestamp)),
      renderMovement,
      (row, item) => addCell(row, `${Number(item.variacao_peso) > 0 ? "+" : ""}${Number(item.variacao_peso).toFixed(1)}g`),
      (row, item) => addCell(row, item.codigo_ean || "—", item.codigo_ean ? "" : "muted-cell"),
      (row, item) => addCell(row, item.produto_identificado && item.nome_produto ? item.nome_produto : "Não identificado", item.produto_identificado ? "" : "muted-cell"),
      (row, item) => addCell(row, item.produto_identificado ? String(item.quantidade ?? 1) : "—", item.produto_identificado ? "" : "muted-cell"),
      renderEfficiency,
      (row, item) => renderThumb(row, item.rosto_url, "Rosto detectado", `Rosto detectado · #${item.id_variacao}`, "face-thumb"),
      (row, item) => renderThumb(row, item.gondola_url, "Câmera gôndola", `Câmera da gôndola · #${item.id_variacao}`, "snap-thumb"),
      (row, item) => renderThumb(row, item.ambiente_url, "Câmera ambiente", `Câmera ambiente · #${item.id_variacao}`, "snap-thumb"),
      renderVideoThumb,
    ], "Nenhuma movimentação registrada pela balança.");
    document.getElementById("dashboardUpdated").textContent = `Atualizado às ${new Intl.DateTimeFormat("pt-BR", { timeStyle: "medium" }).format(new Date())}`;
  } catch (error) {
    document.getElementById("dashboardUpdated").textContent = `Não foi possível atualizar o painel: ${error.message}`;
  } finally {
    loading = false;
  }
}
