"use strict";
const $ = (id) => document.getElementById(id);
const paths = {
  qr: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h3v3h4v4h-3 M14 20v1 M21 14h.1",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4.5 2.6Q12 12 12 14 M12 17h.1",
  image:
    "M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2 M3 17l5-5 4 4 4-6 5 6 M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0",
  expand: "M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5",
  upload: "M4 15v4q0 2 2 2h12q2 0 2-2v-4 M12 16V3 M7 8l5-5 5 5",
  text: "M4 8V5h16v3 M12 5v15 M8 20h8",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0 M16 16l5 5",
  arrow: "M4 12h16 M13 5l7 7-7 7",
  plus: "M4 12h16 M12 4v16",
  close: "M5 5l14 14 M5 19L19 5",
  camera: "M4 6h10q2 0 2 2v8q0 2-2 2H4q-2 0-2-2V8q0-2 2-2 M16 10l6-4v12l-6-4",
  chevron: "M6 9l6 6 6-6",
  play: "M6 4l13 8-13 8z",
  stop: "M5 5h14v14H5z",
  shield: "M12 2l8 3v6q0 7-8 11Q4 18 4 11V5z M8.5 12l2.5 2.5 5-5",
  code: "M7 6l-6 6 6 6 M17 6l6 6-6 6 M14 3l-4 18",
};
function icon(name) {
  return (
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="' +
    (["play", "stop"].includes(name) ? "currentColor" : "none") +
    '" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    paths[name] +
    '"/></svg>'
  );
}
document
  .querySelectorAll("i[data-icon]")
  .forEach((n) => (n.outerHTML = icon(n.dataset.icon)));
const local = location.hostname === "127.0.0.1",
  token = location.hash.slice(1) || sessionStorage.getItem("pairing");
if (token) {
  sessionStorage.setItem("pairing", token);
  history.replaceState(null, "", location.pathname);
}
const video = $("video"),
  sample = $("sample"),
  stage = $("stage"),
  scene = $("scene"),
  overlay = $("overlay");
const audioCtx = window.AudioContext || window.webkitAudioContext;
let camera = null,
  ready = false,
  photoMode = false,
  photos = [],
  seq = 0,
  generation = 0,
  ws = null;
let literal = false,
  alerted = false,
  lastResult = [],
  alertTimer,
  audio,
  watchdog,
  starting = false;
const canvas = document.createElement("canvas"),
  ctx = canvas.getContext("2d", { willReadFrequently: true });
const tiny = document.createElement("canvas"),
  tc = tiny.getContext("2d", { willReadFrequently: true });
tiny.width = tiny.height = 96;
const mobile = /iPhone|Android|iPad/.test(navigator.userAgent);
const devices = $("devices");
$("phone").hidden = !local;
if (!local)
  $("privacy").textContent =
    "Processed on the paired computer. Nothing recorded.";
function notice(msg) {
  $("notice").textContent = msg;
  $("notice").hidden = false;
  clearTimeout(alertTimer);
  alertTimer = setTimeout(() => ($("notice").hidden = true), 7000);
}
function status(text, good = false) {
  $("status").textContent = text;
  $("status").classList.toggle("good", good);
}
function fit() {
  let w = camera ? video.videoWidth : sample.naturalWidth,
    h = camera ? video.videoHeight : sample.naturalHeight;
  if (!w || !h) return;
  const scale = Math.min(stage.clientWidth / w, stage.clientHeight / h);
  scene.style.width = w * scale + "px";
  scene.style.height = h * scale + "px";
}
new ResizeObserver(fit).observe(stage);
video.onresize = fit;
sample.onload = fit;
function beep() {
  if (!audio || !$("sound").checked) return;
  const osc = audio.createOscillator(),
    gain = audio.createGain();
  osc.frequency.value = 830;
  osc.connect(gain);
  gain.connect(audio.destination);
  gain.gain.setValueAtTime(0.09, audio.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + 0.19);
  osc.start();
  osc.stop(audio.currentTime + 0.2);
}
$("sound").onchange = () => {
  if ($("sound").checked && audioCtx) {
    audio ??= new audioCtx();
    audio.resume();
    beep();
  }
};
function snapshot(source) {
  tc.drawImage(source, 0, 0, 96, 96);
  return tc.getImageData(0, 0, 96, 96).data;
}
function unchanged(a, b, box) {
  let delta = 0,
    n = 0;
  for (let y = Math.floor(box[1] * 96); y < box[3] * 96; y++)
    for (let x = Math.floor(box[0] * 96); x < box[2] * 96; x++) {
      let k = (y * 96 + x) * 4;
      delta +=
        Math.abs(a[k] - b[k]) +
        Math.abs(a[k + 1] - b[k + 1]) +
        Math.abs(a[k + 2] - b[k + 2]);
      n += 3;
    }
  return n && delta < 28 * n;
}
function draw(detections) {
  overlay.replaceChildren();
  for (const d of detections) {
    if (!d.is_target && !$("others").checked) continue;
    const [x, y, r, b] = d.box,
      el = document.createElement("div"),
      tag = document.createElement("span");
    el.className =
      "box" +
      (d.is_target ? "" : " other") +
      (y * scene.clientHeight < 35 ? " inside" : "");
    Object.assign(el.style, {
      left: x * 100 + "%",
      top: y * 100 + "%",
      width: (r - x) * 100 + "%",
      height: (b - y) * 100 + "%",
    });
    tag.textContent = d.label[0].toUpperCase() + d.label.slice(1);
    if (d.is_target) {
      const score = document.createElement("b");
      score.textContent = Math.round(d.score * 100) + "%";
      tag.append(score);
    }
    el.append(tag);
    overlay.append(el);
    if (
      tag.getBoundingClientRect().right > scene.getBoundingClientRect().right
    ) {
      tag.style.left = "auto";
      tag.style.right = "-2px";
    }
  }
}
let previous = null;

let attempts = 0;
function refreshBoxes() {
  if (!camera || !previous) return;
  if (
    !video.videoWidth ||
    video.readyState < 2 ||
    performance.now() - previous.at >= 500
  ) {
    previous = null;
    draw([]);
    status("Scanning…");
    return;
  }
  const current = snapshot(video);
  const valid = previous.boxes.filter((d) =>
    unchanged(previous.pixels, current, d.box),
  );
  if (valid.length !== previous.boxes.length) {
    previous.boxes = valid;
    draw(valid);
    if (!valid.some((d) => d.is_target)) status("Scanning…");
  }
}
setInterval(refreshBoxes, 60);
$("others").onchange = () => draw(camera ? previous?.boxes || [] : lastResult);
document.addEventListener("visibilitychange", () => {
  if (document.hidden && camera) {
    previous = null;
    draw([]);
    status("Paused");
  } else if (camera && ws?.readyState === WebSocket.CLOSED) search();
});
function reset() {
  generation++;
  clearTimeout(watchdog);
  if (ws) {
    ws.onclose = null;
    ws.close();
    ws = null;
  }
  lastResult = [];
  previous = null;
  alerted = false;
  draw([]);
}
function closeCamera() {
  const stream = camera;
  camera = null;
  document.body.classList.remove("expanded");
  stream?.getTracks().forEach((t) => {
    t.onended = null;
    t.stop();
  });
  video.srcObject = null;
  video.hidden = true;
  sample.hidden = false;
  $("start").innerHTML = icon("play") + "Start camera";
  $("start").classList.remove("stop");
  $("restore").hidden = !sample.src.startsWith("blob:");
  $("choose").hidden = !$("restore").hidden;
  $("badge").classList.remove("live");
  stage.classList.remove("cameraOn");
  $("mode").textContent = sample.src.startsWith("blob:")
    ? "Your image"
    : "Sample scene";
  fit();
}
function failure(msg) {
  reset();
  closeCamera();
  status("Search stopped");
  notice(msg);
}
function describe(info) {
  const q = info.details,
    box = $("parsed");
  if (!q || photoMode) {
    box.hidden = true;
    return;
  }
  const parts = [
    q.name,
    ...q.colors,
    q.size,
    q.shape !== q.name ? q.shape : "",
  ].filter(Boolean);
  box.hidden =
    parts.length < 2 &&
    !info.blocked &&
    !q.name.includes(" ") &&
    !literal &&
    q.shape !== q.name;
  box.classList.toggle("warn", !!info.blocked);
  box.textContent = info.blocked
    ? q.unsupported.length
      ? "Cannot verify “" +
        q.unsupported.join(" ") +
        "”. Try a reference photo."
      : "Include an object name."
    : parts.join(" · ");
  if (q.size || q.name.includes(" ") || q.shape === q.name) {
    const help = document.createElement("small");
    help.textContent = [
      q.size ? "Size uses box area. Small <5%, large ≥20% of frame." : "",
      q.name.includes(" ")
        ? "Treated as one name. Extra words are not verified separately."
        : "",
      q.name === q.shape ? "Flat shape · score shows contour fit." : "",
    ]
      .filter(Boolean)
      .join(" ");
    box.append(help);
  }
  if (!box.hidden) {
    const edit = document.createElement("button");
    edit.type = "button";
    edit.textContent = "Edit";
    edit.onclick = () => {
      $("label").focus();
      $("label").select();
    };
    box.append(edit);
    if (q.name || info.blocked) {
      const override = document.createElement("button");
      override.type = "button";
      override.textContent = literal ? "Parse details" : "Use as one name";
      override.onclick = () => {
        literal = !literal;
        search();
      };
      box.append(override);
    }
  }
}
async function search() {
  reset();
  const id = generation;
  if (!ready) return;
  if (!token) {
    failure("This link is incomplete. Scan the QR code again.");
    return;
  }
  const label = photoMode ? "My item" : $("label").value.trim();
  document
    .querySelectorAll(".chips button")
    .forEach((b) =>
      b.classList.toggle(
        "active",
        b.textContent.toLowerCase() === label.toLowerCase(),
      ),
    );
  if (!label || (photoMode && !photos.length)) {
    status(photoMode ? "Add a reference photo" : "Enter an object name");
    return;
  }
  if (!camera) {
    try {
      await sample.decode();
    } catch {
      return;
    }
    if (generation !== id) return;
    fit();
  }
  status("Searching…");
  const socket = new WebSocket(
    (local ? "ws://" : "wss://") + location.host + "/stream",
  );
  ws = socket;
  const fresh = () => id === generation;
  function watch() {
    clearTimeout(watchdog);
    watchdog = setTimeout(() => {
      if (fresh())
        failure("No response. Check the computer and Wi-Fi, then start again.");
    }, 25000);
  }
  watch();
  let at,
    pixels,
    sent,
    count = 0;
  function capture() {
    if (!fresh() || socket.readyState !== 1) return;
    if (document.hidden && camera) {
      setTimeout(capture, 250);
      clearTimeout(watchdog);
      return;
    }
    const src = camera ? video : sample;
    const w = camera ? video.videoWidth : sample.naturalWidth,
      h = camera ? video.videoHeight : sample.naturalHeight;
    if (!w || !h || (camera && video.readyState < 2)) {
      setTimeout(capture, 60);
      return;
    }
    at = performance.now();
    sent = ++seq;
    watch();
    canvas.width = Math.round((w * 640) / Math.max(w, h));
    canvas.height = Math.round((h * 640) / Math.max(w, h));
    if (Math.min(canvas.width, canvas.height) < 12) {
      failure("This image is too narrow. Choose another image.");
      return;
    }
    ctx.drawImage(src, 0, 0, canvas.width, canvas.height);
    pixels = snapshot(canvas);
    canvas.toBlob(
      (blob) => {
        if (!fresh() || socket.readyState !== 1) return;
        if (!blob) {
          failure("Unable to capture an image. Retry the camera.");
          return;
        }
        const header = new DataView(new ArrayBuffer(12));
        header.setUint32(0, sent);
        header.setFloat64(4, at);
        socket.send(new Blob([header, blob]));
      },
      "image/jpeg",
      0.78,
    );
  }
  socket.onopen = () => {
    if (fresh()) socket.send(token);
  };
  socket.onclose = () => {
    if (fresh()) failure("Connection closed. Check Wi-Fi and reopen FindIt.");
  };
  socket.onmessage = (event) => {
    if (!fresh()) return;
    const data = JSON.parse(event.data);
    if (data.error) {
      if (data.error.startsWith("Another camera") && attempts < 3) {
        attempts++;
        socket.onclose = null;
        clearTimeout(watchdog);
        setTimeout(() => {
          if (fresh()) search();
        }, 180);
        return;
      }
      attempts = 0;
      failure(data.error);
      return;
    }
    if (data.ready) {
      socket.send(
        JSON.stringify({
          label,
          threshold: +$("confidence").value / 100,
          literal,
          photos: photoMode ? photos : [],
          strict: $("strict").checked,
        }),
      );
      return;
    }
    if (data.details) describe(data);
    if (data.blocked) {
      reset();
      status("Edit your description");
      return;
    }
    if (data.configured) {
      attempts = 0;
      capture();
      return;
    }
    if (data.seq !== sent) return;
    count++;
    const live = !!camera;
    if (!live && count < 3) {
      capture();
      return;
    }
    const current = live ? snapshot(video) : null;
    const valid = live
      ? data.detections.filter(
          (d) =>
            performance.now() - at < 500 && unchanged(pixels, current, d.box),
        )
      : data.detections;
    previous = { at, pixels, boxes: valid };
    lastResult = valid;
    draw(valid);
    const hits = valid.filter((d) => d.is_target).length;
    if (hits) {
      status(hits > 1 ? hits + " matches found" : "Object found", true);
      if (!alerted) beep();
      alerted = true;
    } else {
      status(live ? "Scanning…" : "No match in this image");
      if (data.state !== "found") alerted = false;
    }
    if (live)
      setTimeout(
        capture,
        Math.max(0, (mobile ? 75 : 33) - (performance.now() - at)),
      );
    else {
      clearTimeout(watchdog);
      socket.onclose = null;
      socket.close();
      ws = null;
    }
  };
}
$("form").onsubmit = (e) => {
  e.preventDefault();
  $("label").blur();
  search();
};
$("label").oninput = () => {
  literal = false;
  reset();
  $("parsed").hidden = true;
  status("Press the arrow to search");
};
document.querySelectorAll(".chips button").forEach(
  (b) =>
    (b.onclick = () => {
      $("label").value = b.textContent;
      literal = false;
      search();
    }),
);
$("confidence").oninput = (e) => {
  $("pct").value = e.target.value + "%";
  e.target.style.setProperty("--pct", (e.target.value - 10) * 1.25 + "%");
};
$("confidence").onchange = search;
$("strict").onchange = search;
function tab(photo) {
  photoMode = photo;
  $("nameTab").setAttribute("aria-pressed", !photo);
  $("photoTab").setAttribute("aria-pressed", photo);
  $("photos").hidden = !photo;
  $("names").hidden = photo;
  search();
}
$("nameTab").onclick = () => tab(false);
$("photoTab").onclick = () => tab(true);
async function listCameras() {
  try {
    const available = (await navigator.mediaDevices.enumerateDevices()).filter(
      (d) => d.kind === "videoinput" && d.deviceId,
    );
    const active =
      camera?.getVideoTracks()[0]?.getSettings().deviceId || devices.value;
    devices.replaceChildren(
      new Option(mobile ? "Back camera" : "Default camera", ""),
    );
    if (mobile) devices.add(new Option("Front camera", "front"));
    available.forEach((d, i) =>
      devices.add(new Option(d.label || "Camera " + (i + 1), d.deviceId)),
    );
    if ([...devices.options].some((o) => o.value === active))
      devices.value = active;
  } catch {}
}
async function start() {
  if (starting || !ready) return;
  if (photoMode && !photos.length) {
    notice("Add a photo of your item first.");
    return;
  }
  if (!photoMode && !$("label").value.trim()) {
    $("label").focus();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    notice(
      "Camera unavailable. Check the certificate and reopen in Safari or Chrome.",
    );
    return;
  }
  starting = true;
  reset();
  closeCamera();
  status("Opening camera…");
  $("start").disabled = true;
  const id = devices.value;
  try {
    const constraints = {
      width: { ideal: 1280 },
      height: { ideal: 960 },
      ...(id && id !== "front"
        ? { deviceId: { exact: id } }
        : { facingMode: { ideal: id === "front" ? "user" : "environment" } }),
    };
    camera = await navigator.mediaDevices.getUserMedia({
      video: constraints,
      audio: false,
    });
    video.srcObject = camera;
    video.hidden = false;
    sample.hidden = true;
    await video.play();
    camera.getVideoTracks()[0].onended = () =>
      failure("Camera disconnected. Select another camera and start again.");
    $("start").innerHTML = icon("stop") + "Stop camera";
    $("start").classList.add("stop");
    $("badge").classList.add("live");
    stage.classList.add("cameraOn");
    $("mode").textContent = "Live camera";
    $("choose").hidden = $("restore").hidden = true;
    fit();
    listCameras();
    search();
  } catch (e) {
    failure(
      e.name === "NotAllowedError"
        ? "Camera access denied. Allow camera access in system or browser settings and retry."
        : e.name === "NotFoundError"
          ? "No camera found. Connect a camera or open an image."
          : "Camera unavailable. Close other camera apps or select another camera.",
    );
  } finally {
    starting = false;
    $("start").disabled = false;
  }
}
devices.onchange = () => {
  if (camera) start();
};
$("start").onclick = () => {
  if (camera) {
    reset();
    closeCamera();
    $("restore").hidden = !sample.src.startsWith("blob:");
    $("choose").hidden = !$("restore").hidden;
    search();
  } else start();
};
window.addEventListener("pagehide", () => {
  reset();
  closeCamera();
  photos = [];
});
$("expand").onclick = () => document.body.classList.toggle("expanded");
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") document.body.classList.remove("expanded");
});
function show(id) {
  for (const el of $("dialog").querySelectorAll(":scope > div"))
    el.hidden = el.id !== id;
  $("dialog").showModal();
}
document.querySelector(".close").onclick = () => $("dialog").close();
$("help").onclick = () => show("helpText");
$("choose").onclick = () => $("still").click();
function loadStill(url) {
  reset();
  if (sample.src.startsWith("blob:")) URL.revokeObjectURL(sample.src);
  sample.src = url;
  $("mode").textContent = url === "desk.png" ? "Sample scene" : "Your image";
  $("restore").hidden = url === "desk.png";
  $("choose").hidden = !$("restore").hidden;
  sample
    .decode()
    .then(search)
    .catch(() => {
      notice("Try a JPEG or PNG image.");
      if (url !== "desk.png") loadStill("desk.png");
    });
}
$("still").onchange = (e) => {
  if (e.target.files[0]) loadStill(URL.createObjectURL(e.target.files[0]));
  e.target.value = "";
};
$("restore").onclick = () => loadStill("desk.png");
let box, anchor, ref;
const crop = $("crop"),
  cc = crop.getContext("2d");
function renderCrop() {
  cc.drawImage(ref, 0, 0);
  cc.fillStyle = "#0007";
  cc.fillRect(0, 0, crop.width, crop.height);
  const [x, y, r, b] = box.map(
    (n, i) => n * (i % 2 ? crop.height : crop.width),
  );
  cc.drawImage(ref, x, y, r - x, b - y, x, y, r - x, b - y);
  cc.strokeStyle = "#53ff85";
  cc.lineWidth = Math.max(crop.width, crop.height) / 160;
  cc.strokeRect(x, y, r - x, b - y);
}
function point(e) {
  const rect = crop.getBoundingClientRect();
  return [
    (e.clientX - rect.x) / rect.width,
    (e.clientY - rect.y) / rect.height,
  ].map((n) => Math.max(0, Math.min(1, n)));
}
crop.onpointerdown = (e) => {
  anchor = point(e);
  crop.setPointerCapture(e.pointerId);
};
crop.onpointermove = (e) => {
  if (!anchor) return;
  const [x, y] = anchor,
    [r, b] = point(e);
  box = [Math.min(x, r), Math.min(y, b), Math.max(x, r), Math.max(y, b)];
  if (box[2] > box[0] && box[3] > box[1]) renderCrop();
};
crop.onpointerup = crop.onpointercancel = () => (anchor = null);
$("add").onclick = () => $("reference").click();
$("reference").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = "";
  const image = new Image();
  image.src = URL.createObjectURL(file);
  try {
    await image.decode();
    ref = document.createElement("canvas");
    const ratio = 800 / Math.max(image.width, image.height);
    crop.width = ref.width = Math.round(image.width * ratio);
    crop.height = ref.height = Math.round(image.height * ratio);
    ref.getContext("2d").drawImage(image, 0, 0, ref.width, ref.height);
    box = [0.1, 0.1, 0.9, 0.9];
    renderCrop();
    show("cropText");
  } catch {
    notice("Choose a JPEG or PNG photo.");
  } finally {
    URL.revokeObjectURL(image.src);
  }
};
function thumbs() {
  $("thumbs").replaceChildren();
  $("add").hidden = photos.length >= 10;
  photos.forEach((p, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.title = "Remove photo " + (i + 1);
    b.innerHTML = icon("close");
    const img = new Image();
    img.src = "data:image/jpeg;base64," + p.jpeg;
    b.append(img);
    b.onclick = () => {
      photos.splice(i, 1);
      thumbs();
    };
    $("thumbs").append(b);
  });
  search();
}
$("save").onclick = () => {
  if (box[2] - box[0] < 0.03 || box[3] - box[1] < 0.03) {
    $("cropText").querySelector("p").textContent =
      "Draw a larger box around your item.";
    return;
  }
  photos.push({ box, jpeg: ref.toDataURL("image/jpeg", 0.84).split(",")[1] });
  $("dialog").close();
  thumbs();
};
$("dialog").onclose = () => {
  ref = null;
  crop.width = 1;
};
const bridge = window.webkit?.messageHandlers?.findit;
$("source").onclick = () => {
  if (bridge) bridge.postMessage("source");
  else location.href = "/source.zip";
};
async function sharing(action) {
  const response = await fetch("/phone/" + action, {
    method: "POST",
    headers: { "X-Findit": token },
  });
  const info = await response.json();
  if (!response.ok) throw Error(info.detail || "Could not connect.");
  return info;
}
$("phone").onclick = async () => {
  reset();
  if (camera) closeCamera();
  status("Ready for phone");
  try {
    const data = await sharing("start");
    $("qr").src = "data:image/png;base64," + data.qr;
    $("qr").hidden = false;
    $("phone").innerHTML = icon("qr") + "Phone sharing on";
    $("address").textContent = data.host;
    $("certificate").textContent = bridge
      ? "Show certificate in Finder"
      : "Save certificate";
    show("pairText");
  } catch (e) {
    notice(e.message);
  }
};
$("certificate").onclick = async () => {
  if (bridge) {
    bridge.postMessage("certificate");
    return;
  }
  const response = await fetch("/phone/certificate", {
    method: "POST",
    headers: { "X-Findit": token },
  });
  if (!response.ok) return;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await response.blob());
  a.download = "FindIt.cer";
  a.click();
};
$("unpair").onclick = async () => {
  await sharing("stop");
  $("phone").innerHTML = icon("qr") + "Connect phone";
  $("dialog").close();
};
async function boot() {
  try {
    const info = await (await fetch("/healthz")).json();
    if (info.failed) {
      failure("Model failed to load. Reopen the fully extracted app.");
      status("Detector unavailable");
      return;
    }
    if (!info.ready) {
      setTimeout(boot, 400);
      return;
    }
    ready = true;
    $("start").disabled = false;
    search();
  } catch {
    status("Waiting for computer…");
    setTimeout(boot, 1500);
  }
}
listCameras();
fit();
boot();
